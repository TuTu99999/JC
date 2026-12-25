# Android: Developer và Approver

Cập nhật ngày 09/12/2026. Theo quyết định mới, ứng dụng Android chỉ phục vụ Developer và Approver. Admin quản trị qua web. Backend và JC không thay đổi trong đợt này.

## Phạm vi mobile

- Giữ Kotlin/Views/XML, một Activity, Fragment + Nav Graph, MVVM + Repository, một bộ layout dùng chung Live/Preview.
- Developer: Trang chủ / Công việc / Dự án / Tài khoản. Approver có thêm tab Thẻ; tiêu đề trang là Thẻ của tôi.
- Tài khoản có nhiều quyền được hợp các công việc tương ứng trong dự án đang chọn. Cờ Admin không bổ sung menu, quyền ký hay quyền đọc dự án khác trên Android.
- Chỉ nhận các dự án có membership Developer hoặc Approver. Không dựa vào quyền đọc toàn hệ thống của Admin; không chuyển Operator/Auditor thành vai trò mobile.
- Tài khoản chỉ có Admin hoặc không có membership mobile hợp lệ vào màn thông báo dùng web, có Kiểm tra lại quyền, Hướng dẫn và Đăng xuất. Khi được cấp membership mobile, có thể tải lại quyền và chọn dự án.
- Gỡ các Fragment và destination quản trị: tài khoản/thành viên, quản lý thẻ, cấp thẻ, cấp/hủy khoản cấp, chính sách, đóng băng phát hành và audit. Gỡ menu, shortcut, layout và mã chỉnh sửa quản trị tương ứng.
- Route guard chặn toàn bộ tên route Admin cũ, kể cả tài khoản Admin + Developer/Approver. Công cụ nâng cao cũng chặn tool/command quản trị tại repository boundary.
- Các công cụ thẻ và thông báo thẻ chỉ lấy dữ liệu của chủ thẻ. Admin + Approver không được mở rộng danh sách thành thẻ của người khác.
- Android không còn gửi lệnh cá nhân hóa hoặc đồng bộ thu hồi thẻ. Các phương thức bridge cũ trả ADMIN_WEB_REQUIRED để không vô tình gọi lại qua mã tương thích.
- Giữ cờ is_admin và các cấu trúc hợp đồng backend cần cho tương thích; không sửa ý nghĩa tài khoản trên máy chủ.
- Giữ bằng chứng khôi phục của các thao tác cũ. Thao tác quản trị dẫn hướng dùng web, không tự phát lại hay xóa journal. Đổi phiên bản nav graph bỏ trạng thái điều hướng cũ có Fragment Admin đã bị gỡ; journal nghiệp vụ vẫn giữ trên đĩa.
- Hướng dẫn ViewPager trên Android chỉ giới thiệu Developer và Approver. Admin không còn trang hướng dẫn thao tác quản trị trong app.
- Giữ nguyên dialog, xác nhận PIN và bộ quản lý trạng thái hạn mức hiện có. PIN đổi mới đúng 6 số; PIN xác thực cũ vẫn 6–12 số. PIN không vào StateFlow, SavedState hay journal.

## Phase 5: luồng Developer đã triển khai

- Form tạo/sửa yêu cầu dùng ba bước APK / Thiết bị, người duyệt, lý do / Kiểm tra. Draft và bước nằm trong ViewModel để xoay màn hình không gửi lại; không tự khôi phục thao tác ghi sau process death.
- Gán trước artifact từ kho hoặc kết quả upload, chỉ nhận artifact của dự án đích. Đổi môi trường xóa thiết bị/người duyệt cũ. Từng bước kiểm tra số người duyệt theo policy (quorum), loại bản thân và người trùng; hiển thị khi môi trường thiếu thiết bị hoặc thiếu người duyệt.
- Lưu nháp không gửi duyệt. Nút gửi ở bước cuối thực hiện save rồi submit với hai ý định/mã idempotency khác nhau. Nếu save xong mà submit lỗi, giữ request ID/revision đã lưu; không tạo thêm draft khi tiếp tục gửi.
- Trước save, tải lại catalog và so sánh những trường liên quan tới bản review. Nếu thiết bị, artifact, người duyệt hoặc policy thay đổi, quay lại bước phù hợp để người dùng kiểm tra lại. Lỗi revision phải tải lại; không tự ghi đè.
- Khi mất phản hồi, khóa chỉnh sửa ý định đang chờ và chỉ cho thao tác tiếp tục có xác nhận với cùng payload/key của bước bị lỗi. Không dùng nội dung form mới cho replay. Có đường mở yêu cầu đã lưu và Trung tâm khôi phục; journal tiếp tục chặn ghi trùng sau process death.
- Gửi/rút/gửi lại xác nhận đúng yêu cầu/revision. Repository đọc request trước khi mutation để chặn ghi nhầm dự án, người sở hữu hoặc revision; replay xác thực phạm vi/quyền nhưng có thể lấy lại kết quả idempotency của trạng thái đã đổi.
- Upload dùng SAF, giữ giới hạn 100 MiB và đối chiếu hash/size trả từ backend. Trùng hash + size trong cùng dự án có thể dùng artifact hiện có; không tạo phiên bản giả. Kết quả đưa sang tạo yêu cầu bằng artifact ID thật.
- Tiến trình upload lấy số byte ghi thực tế của transport, không chạy phần trăm theo thời gian. Gửi hết byte chuyển sang trạng thái chờ backend kiểm tra; chưa báo APK được ghi nhận cho tới khi nhận/đối chiếu artifact hợp lệ. Không có số byte thì dùng spinner.
- Rollback hiển thị phiên bản hiện tại/đích, thiết bị, người duyệt và lý do. Xác nhận gắn cả baseline hiện tại; repository đọc lại baseline trước khi tạo draft. Tạo rollback không gọi runner, không cài APK, không tái dùng approval.
- Hợp đồng rollback hiện tại không có trường expected baseline trong payload. Nếu baseline đổi trong khoảng sau kiểm tra và trước khi backend tạo draft, app giữ draft backend đã tạo và đưa cảnh báo yêu cầu xem lại. Chi tiết tải lịch sử thật để hiển thị phiên bản; chỉ mở gửi khi baseline và target còn phù hợp, nếu stale có lối tạo yêu cầu mới.
- Phân quyền backend/bridge/JC giữ nguyên. Kiểm tra JVM/build/lint; chưa chạy test UI hoặc live.

## Phase 6: luồng Approver đã triển khai

- Review hiển thị app/phiên bản, yêu cầu/bản sửa, thiết bị, người gửi và lý do. Quyền thêm/bớt có số lượng và danh sách mở rộng; hash/chứng chỉ, descriptor JSON/TLV, chữ ký và thông tin khóa nằm trong mục Thông tin kỹ thuật, có thể chọn/copy khi cần.
- Màn ký có bản tóm tắt thao tác, phiên bản, thiết bị, request/revision, thẻ và hai thời hạn. Xác nhận PIN gắn với challenge, scope và đời kết nối; kết nối lại cùng Card ID cũng bỏ consent. Đọc số dư và sức chứa biên nhận thật khi chuẩn bị challenge native và kiểm tra lại trước APDU. Trước APDU, tải lại review và chặn nếu revision, baseline, APK, phân công, freeze, policy hoặc tiến độ duyệt thay đổi. Backend tiếp tục kiểm tra các điều kiện trong giao dịch; kiểm tra trước ở Android không loại trừ được cuộc đua trên máy chủ.
- Chỉ báo máy chủ đã ghi nhận chữ ký khi đọc được RecordedDecision. Tách chữ ký cá nhân khỏi quorum và điều kiện triển khai. Nếu không tải được tiến độ mới, giữ kết quả ký đã biết nhưng không báo lại quorum cũ như kết quả mới. Kết quả chưa rõ chỉ đọc/hoàn tất bằng chứng cũ, không ký lại tự động.
- Thẻ cá nhân có lối vào Hồ sơ / Đổi PIN / Biên nhận, giữ Hạn mức ký riêng. Phân biệt chưa cấp, sai chủ, chưa xác thực, khóa PIN và thu hồi; hiển thị số lần thử thực từ bridge. Fingerprint/key version/counter được chuyển vào mục kỹ thuật, không gọi fingerprint là vân tay sinh trắc.
- Khoản cấp mở xác nhận PIN ngay từ chi tiết khoản, gắn đúng grant, chủ, thẻ, hạn nhận, scope và đời kết nối. Đối chiếu lại grant backend với bản native trước khi nhận. Chỉ báo hoàn tất sau trạng thái ACCEPTED, đọc lại thẻ và số dư SYNCED khớp nhau; không tự tăng số dư trên Android.
- Khi nhận chưa rõ hoặc trạng thái CLAIMING/PENDING_RECONCILIATION, dùng đối soát thay cho nhận mới. Journal cũ được kiểm tra khi mở lại màn; không mất khóa an toàn chỉ vì tạo lại ViewModel. Đối soát không gọi claim. PIN không vào journal/StateFlow/SavedState.
- Màn Biên nhận riêng có tab Trên thẻ / Đã lưu, RecyclerView, đếm thật n/32, counter uint64 giữ dạng chuỗi và phân trang bản lưu backend. Có thể đọc bản lưu khi chưa chọn dự án hoặc chưa kết nối thẻ. Archive xác nhận đúng thẻ/danh sách, đọc lại trước ghi và chỉ báo thành công sau bridge xác minh/archive/ACK cùng readback; không xóa cục bộ hay reset counter.
- Kết quả triển khai mô tả trạng thái thật, phiên bản/hash quan sát và cách mở ứng dụng đích nếu có launcher. Quyền prepare đã chuyển sang Approver theo backend mới; dispatch chạy từ Android vẫn chờ hợp đồng JC cập nhật.
- Hướng dẫn luồng chính và nhận hạn mức đã cập nhật theo các lối vào mới. Live/Preview dùng cùng XML, Preview tiếp tục chỉ đọc.

## Tương thích triển khai

Backend BE1–BE5 đã chuyển prepare/run sang Approver. Android cho phép Approver chuẩn bị nếu không phải người tạo yêu cầu. Backend tiếp tục kiểm quorum, freeze, thời hạn và đối soát. Người chạy phải là người prepare và còn role Approver.

Bridge/runner JC hiện có vẫn kiểm OPERATOR và operator_id nên Android chưa gửi POST /deployments/{id}/run. Nút chạy bị khóa và có giải thích, lượt PREPARED giữ nguyên để theo dõi. Đây là phụ thuộc bridge, không còn là phụ thuộc quyền backend. Chỉ bật dispatch sau khi xác minh hợp đồng bridge mới và chạy kiểm thử tương ứng.

## Công việc tiếp theo

- Rà soát hiển thị và luồng Developer/Approver trên thiết bị khi nghiệm thu.
- Bổ sung dữ liệu công việc thực trên Trang chủ nếu API đáp ứng đúng phạm vi; không dùng số mẫu làm fallback Live.
- Chờ JC đồng bộ quyền/shape triển khai, luồng xác nhận thay đổi hồ sơ bằng thẻ và hợp đồng nhật ký APDU theo phiên/chủ thẻ.
- Quản lý tài khoản, thẻ, hạn mức, định danh/ảnh có consent và cấu hình hệ thống thực hiện qua web.
- Nghiệm thu Live với Oracle/PCSC, bridge, backend và runner: thay đổi quyền, quorum/freeze, APK bị sửa, phê duyệt dùng lại, kết quả chưa rõ và rollback.

Không chạy test UI trong đợt này theo yêu cầu của người dùng. JVM/build/lint không thay thế kiểm chứng Live.

## Kiểm tra sau khi dọn Admin

- 175 test JVM Live và 178 test JVM Preview đều qua.
- Build APK Live/Preview thành công; lint 0 lỗi, 76 cảnh báo còn lại.
- Kiểm tra route Admin cũ, tài khoản chỉ Admin, tài khoản kiêm role, lọc dự án theo membership thực, tool quản trị bị chặn và giữ bằng chứng khôi phục cũ.
- Không chạy test UI hoặc thử với backend/bridge/runner Live.

## Đồng bộ backend mới — 09/12/2026

- Đọc thẻ cá nhân qua GET /me/profile rồi GET /cards/{id}, đối chiếu ID/chủ thẻ. Các luồng cá nhân không gọi GET /cards dành cho Admin. Danh sách hạn mức dùng thêm GET /me/quota-grants để giữ thẻ cũ có khoản cấp; dữ liệu vẫn được kiểm tra owner.
- Chuyển guard prepare, cấu hình runner và quyền chuẩn bị sang Approver; chặn SELF_DEPLOY_FORBIDDEN. Không cấp lại Operator và không mở quyền Admin trên Android. Dispatch tới bridge cũ vẫn bị chặn rõ ràng.
- Màn Đổi mật khẩu nằm trong Tài khoản, gọi POST /auth/change-password với Idempotency-Key. Mật khẩu mới 10–1024 ký tự, khác mật khẩu cũ, có xác nhận. Không lưu input vào ViewModel/SavedState/journal, xóa input sau submit/khi rời màn. Không tự retry khi kết quả chưa rõ. Backend giữ phiên hiện tại và thu hồi các phiên khác.
- Trang chủ/Công việc đọc GET /projects/{id}/work-summary. Xóa số liệu cũ khi đổi dự án/phiên; tải lại khi vào trang hoặc refresh; lỗi không bị thay bằng số 0 giả.
- Danh sách APK đọc API theo dự án với limit/offset đến hết trang. Có tùy chọn hiện bản lưu trữ. Developer chỉ lưu trữ/khôi phục APK do mình tải lên, nhập lý do và xác nhận đúng ID/version; gửi expected_version và khóa idempotency. Retry dùng nguyên key/body/version, không tạo thao tác mới. Backend chặn APK đang được dùng trong yêu cầu chưa hoàn tất.
- Giữ APK đã lưu trữ trong dữ liệu lịch sử; không dùng làm đích rollback mới. Preview cập nhật các API đọc tương ứng và tiếp tục chặn mutation.
- Phiên sửa định danh/ảnh có consent đã có ở backend, nhưng phần chủ thẻ ký/hoàn tất vẫn cần hợp đồng JC. Không gọi API self-upload cũ để thay cho consent và không khôi phục màn Admin.
- 195 test Live + 198 test Preview đều qua; hai APK build thành công. Không chạy test UI hoặc thử backend/bridge/runner Live.
