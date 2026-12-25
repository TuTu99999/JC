# Quyết định hợp đồng ReleasePass

## 2026-12-22 — Trang chi tiết quản lý thẻ

- Yêu cầu chốt: Admin chỉ xem hồ sơ/ảnh trên web. Chủ thẻ Developer/Approver tự sửa tại Thẻ của tôi → Hồ sơ; form tạo nội dung đã validate, sau đó chủ thẻ xác nhận bằng PIN trong bridge để ghi lên thẻ và đồng bộ DB. API hiện có mở cho đúng chủ thẻ, vẫn tương thích các yêu cầu Admin cũ. Không mở quyền hoàn tất hộ người khác, không đổi mã nhân viên/Card ID, không bỏ xác thực chữ ký/counter/phiên bản. Khi lỗi mạng chưa rõ kết quả, retry giữ nguyên ý định/nội dung và khóa chỉnh form để tránh gửi trùng.
- Các cập nhật PENDING được lấy từ GET `/cards/{id}/profile-changes` của thẻ hiện tại trong Hồ sơ, phân trang 10, polling 10 giây khi trang visible và dừng theo lỗi quyền/xác thực. Bấm xác nhận mở đúng yêu cầu; thông báo thành công chỉ sau khi đọc lại COMPLETED từ backend.
- PIN & bảo mật có ô Đổi PIN rộng phía trên và Quên PIN / Mở khóa thẻ cạnh nhau phía dưới. `/my-card/change-pin` là trang đổi PIN riêng thay redirect về `/my-card/pin`; Quên PIN và Mở khóa thẻ giữ nguyên ý nghĩa và xác minh. Đường dẫn con không làm mất kết nối thẻ trong phiên.
- Danh sách Admin mở trang `/admin/cards/:cardId` thay drawer; đường dẫn query cũ `?card=...` chuyển tiếp và giữ tab/bộ lọc. Giữ guard `admin.cards`, API và các kiểm tra quyền hiện có; không thay backend/app/NVM.
- Chi tiết luôn tra theo Card ID, không chọn theo chủ thẻ hoặc tự thay bằng thẻ khác khi không tìm thấy. Danh sách và đầu trang hiển thị mã thẻ để phân biệt lịch sử cấp lại của cùng tài khoản.
- Trạng thái thu hồi là của từng thẻ. Thẻ đã thu hồi không dùng badge hiệu lực màu xanh để gợi ý vẫn sử dụng được; thời hạn cũ là dữ liệu lịch sử, không cho chỉnh chính sách hoặc thu hồi lại. Trạng thái kết nối vật lý không được dùng thay cho trạng thái chấp nhận nghiệp vụ của backend.

## 2026-12-22 — Quên PIN và mở khóa lượt thử là hai nghiệp vụ riêng

- UI có hai thẻ lựa chọn và hai trang `/my-card/forgot-pin`, `/my-card/unlock`; Admin có hai hàng đợi Quên PIN / Mở khóa thẻ. Không gộp vào một nút hoặc yêu cầu người dùng đổi PIN để mở khóa.
- `RecoveryRequest.purpose` là `PIN_RESET` hoặc `PIN_UNLOCK`. Request cũ mặc định PIN_RESET; API lọc theo mục đích, phân trang 10 và thông báo yêu cầu đang mở ở luồng còn lại. Một thẻ chỉ có một yêu cầu đang mở, cả hai luồng dùng chung giới hạn và cơ chế Admin xác minh/duyệt.
- Quên PIN giữ giao thức recovery hiện có: chủ thẻ nhập PIN mới trong iframe cục bộ, mở K qua đường khôi phục rồi bọc lại K. Backend/Admin không nhận PIN. Dữ liệu, ảnh và khóa ký không bị cấp lại.
- Mở khóa không dùng PIN, không giải bọc K và không thay OwnerPIN. Applet chỉ gọi `resetAndUnblock()` sau khi xác minh vé backend gắn nonce, danh tính thẻ/chủ thẻ, phiên bản khóa, thế hệ PIN và bộ đếm mở khóa riêng. Vé chỉ được cấp cho yêu cầu đúng mục đích đã được Admin khác chủ thẻ duyệt.
- APDU mới 7B/7C/7D dùng domain ký riêng. Applet ghi journal STAGED bền trước khi mở khóa; khi mất điện phải đối soát cùng vé trước thao tác PIN tiếp theo. Phát lại vé hoàn tất chỉ trả biên nhận, không cấp thêm lượt thử. Backend đối soát biên nhận idempotent và chỉ xóa phiên xác thực thẻ; không đổi PIN expiry/generation, RecoverySecret, keyVersion hay approval đã có.
- Capability byte thứ 15 được chứng minh khi enrollment bằng chữ ký thẻ. Thẻ cũ mặc định không hỗ trợ; không thay CAP/NVM tại chỗ, không suy diễn khả năng từ tên file hoặc lách xác thực. Slot mới dùng CAP `build/card-unlock`; slot đang tồn tại giữ CAP riêng. Giao diện báo rõ tính năng chưa hỗ trợ và giữ dữ liệu.
- Migration 0022 bổ sung trường, giữ nguyên bản ghi cũ. Đã tạo backup mã hóa cả hệ thống ở D/E và thử phục hồi thành công trước khi cập nhật môi trường đang dùng.

## 2026-12-15 — Tách reload khỏi việc kết thúc kết nối

- F5/unmount/route change không phải logout. Không gọi release từ pagehide hoặc cleanup của ConnectionLifetime. Iframe mới lấy snapshot qua API đã xác thực của phiên đăng nhập gốc, không tin hint trong storage và không tự xác thực PIN.
- Chỉ luồng kết thúc phiên hoặc nút Ngắt kết nối yêu cầu nhả reader. AuthProvider giữ frame tồn tại đủ lâu để gửi POST release và nhận ack, có giới hạn đợi 2 giây khi bridge không trả lời; yêu cầu keepalive đã gửi vẫn được phép hoàn tất khi frame đóng. Giữ token trong bộ nhớ iframe đến khi bắt đầu nhả reader, không ghi token/PIN ra persistent browser storage. Login expiry gốc không đổi.
- Bằng chứng: kiểm browser thật với Oracle trong NVM/schema riêng, F5 giữ bridge ownership và frame mới khôi phục đúng identity; explicit release/logout vẫn nhả thẻ. Không thay applet, hạn PIN hay dữ liệu thẻ demo.

## 2026-12-15 — Tổng quan yêu cầu theo ảnh đã duyệt

- Áp dụng bản ảnh cuối: bỏ hoàn toàn card summary APK/trạng thái; một card Thông tin yêu cầu với môi trường, thiết bị, người tạo, người duyệt, thời điểm tạo, lý do và mã rút gọn/copy đủ ID. Nút nằm cuối card, căn phải, responsive. Không hiển thị Revision/hash/bảng Lượt duyệt trên Tổng quan; revision vẫn gửi trong các mutation và kiểm ở backend.
- Giữ các component nghiệp vụ RequestActions/ApprovalActions và permission helper cũ, chỉ thêm cách trình bày compact. Không chuyển vai trò hoặc thêm quyền qua UI. Không mất sửa draft/rút/gửi lại/reject/hủy/khẩn cấp/prepare và các dialog, lỗi hoặc cơ chế đối soát. Admin không tự có nút ký hoặc gửi yêu cầu của người khác; Approver không được phân công không có nút ký/từ chối.
- Thông tin lấy từ release và member/environment/device cùng project, khớp theo ID; không hardcode giá trị trong ảnh. Mã hiển thị ngắn nhưng clipboard lưu đủ. Khi không tìm thấy môi trường/thiết bị, báo rõ thay vì chọn nhầm bản ghi khác. Thời gian dùng epoch giây và định dạng giờ Việt Nam hiện có.
- Ảnh mới So sánh APK chỉ là đề xuất xem trước; chưa đổi giao diện so sánh theo ảnh đó. Quyền Android vẫn cần cho review; nếu áp dụng sẽ rút gọn không thay đổi/thêm/bỏ, giữ kiểm chứng thật.
- Form Đổi PIN trong Thẻ của tôi được căn giữa, card tối đa 576px/form 420px; ba trường dọc theo thứ tự cũ/mới/nhập lại và nút dưới cùng. Chỉ đổi bố cục/nhãn, PIN vẫn trong iframe, không về React. Bỏ helper độ dài mật khẩu theo yêu cầu, không bỏ ràng buộc 10–1024 ký tự trong validation.

## 2026-12-15 — Lưu trữ triển khai demo cũ, không xóa baseline đã ký

- Người dùng yêu cầu dọn lượt test cũ của operator để demo bằng Approver. Các lượt này còn được thiết bị và yêu cầu tham chiếu, vì vậy lưu trữ qua deployments.archived_at (migration 0018), không xóa cascade hoặc đổi người đã thực hiện. Chỉ đánh dấu đúng 31 lượt SUCCEEDED/CANCELLED của tài khoản operator đã tắt; backup DB mã hóa và kiểm chứng trước, ghi audit sau. Không reset approval đã dùng, hạn mức hoặc trạng thái thiết bị.
- Danh sách deployment/project/device và hai dạng lịch sử/CSV bỏ các lượt đã lưu trữ. Detail trực tiếp theo ID vẫn theo quyền project hiện có; baseline/current-deployment và rollback vẫn đọc bản ghi thật để tránh ký sai trạng thái thiết bị. Không thêm API xóa/lưu trữ công khai, không thay hợp đồng response.
- Nhật ký chỉ hiện trong tab Nhật ký yêu cầu, không lặp khối Hoạt động mới nhất ở Tổng quan/So sánh APK/Bằng chứng. Bỏ raw JSON Chi tiết kỹ thuật. Trạng thái Chờ ký duyệt chỉ dùng khi request PENDING_APPROVAL, API approvals đã trả thành công và không có approval ở revision hiện tại; kết quả kiểm chứng chưa có evidence, chữ ký chưa hợp lệ và chưa được triển khai. Không suy ra rằng thẻ bị lỗi chỉ từ việc chưa có chữ ký. Lỗi hash APK hoặc khóa phát hành vẫn hiển thị đúng và không bị che thành chờ ký.

## 2026-12-15 — Lịch sử Approver tập trung và trang Tài khoản gọn

- Theo yêu cầu người dùng, Approver có một menu Lịch sử → `/history`. Bốn lựa chọn loại: Tất cả, Ký duyệt/hủy duyệt, Triển khai/rollback, Nhận/sử dụng hạn mức; thêm dự án, khoảng ngày và phân trang 10 sự kiện. Bộ lọc/trang nằm trong URL, F5 khôi phục được. Không còn tab Lịch sử trong Hạn mức ký; trang đó tập trung số dư/đọc thẻ/nhận khoản cấp. Giữ Biên nhận thẻ để archive/ACK và Nhật ký yêu cầu để theo dõi một yêu cầu riêng.
- Backend cung cấp `GET /me/activity` và `/me/activity.csv`. Chỉ tài khoản có membership APPROVER, không suy ra quyền này từ Admin. Sự kiện ký/hủy và triển khai chỉ thuộc các dự án đang có role APPROVER; giao dịch hạn mức chỉ của chính user, kể cả thẻ cũ. Khoản nhận không gắn dự án chỉ xuất hiện khi chọn Tất cả dự án. Khi chọn dự án ngoài phạm vi trả 403; không tải dữ liệu rồi lọc quyền ở React. Bằng chứng hạn mức/số dư không tiết lộ qua lịch sử của người khác.
- Dữ liệu được hợp nhất bằng UNION ALL với event ID có tiền tố nguồn, sắp thời gian giảm dần và ID làm khóa phụ; áp dụng lọc/count/offset/limit tại PostgreSQL trước khi tải chi tiết. Mỗi approval/revocation/chuẩn bị-bắt đầu-kết thúc deployment/quota transaction là một sự kiện riêng; không nhân bản do join. Số dư/counter vẫn là chuỗi thập phân. Trạng thái approval/deployment hiển thị trạng thái hiện tại của bản ghi; thời điểm sự kiện là thời điểm thao tác tương ứng.
- CSV xuất toàn bộ sự kiện khớp bộ lọc, không giới hạn ở trang đang xem; dùng cùng quy tắc quyền, chống công thức bảng tính và no-store. Nút Tải CSV nằm bên phải cùng hàng Dòng thời gian phát hành trên cả trang chung và trang project cũ. Bỏ dòng subtitle tên dự án dưới tiêu đề. Developer/Admin không có Approver tiếp tục lịch sử project cũ/rollback theo quyền hiện có; URL lịch sử project cũ của Approver chuyển sang history chung có project filter.
- UI Tài khoản áp dụng phương án ảnh đã được người dùng duyệt: thẻ avatar/tên/vai trò/trạng thái + Đổi mật khẩu bên trái, danh sách dự án/vai trò bên phải, một cột trên mobile. Danh sách chỉ các membership được gán, quá 10 phân trang; không dùng bảng lớn cho một dự án.
- Biên nhận chưa đọc không hiển thị `—/32` hoặc giả số 0; dùng Chưa đọc từ thẻ, chỉ cập nhật số đã đọc thực tế sau xác thực PIN. Theo yêu cầu bỏ hai dòng lượt thử PIN còn lại và chữ ký ECDSA/phiên bản khóa khỏi overview thẻ; không thay logic khóa PIN hay quản lý khóa.

## 2026-12-15 — Form cá nhân tối giản và phản hồi kiểm tra archive

- Thông tin kết nối/định danh thẻ đã có ở khu vực chung nên mọi PersonalCardFrame bỏ nút Ẩn bảng thao tác và dùng `presentation=compact`: ẩn tiêu đề Oracle, Card ID/chủ thẻ, APDU và thông báo kết nối thành công lặp; giữ PIN/nút nghiệp vụ/lỗi. Đây là thay đổi trình bày, không bỏ xác thực PIN hay kiểm chủ thẻ; PIN vẫn ở iframe cục bộ. Ảnh/hồ sơ vẫn ở Thẻ của tôi → Thông tin thẻ/Hồ sơ.
- Kiểm tra biên nhận đã lưu chỉ gọi lại GET /me/receipt-archives; hiển thị đang kiểm tra rồi số lượng/không có biên nhận và thời điểm. Không đánh đồng kiểm tra server với việc archive trên thẻ: việc sau vẫn cần PIN và kiểm chữ ký trước ACK.
- Chức vụ của approver demo chưa được nhập (null/chuỗi rỗng trong cả API người dùng và managed-profile). Dùng nhãn Chưa cập nhật cho trường trống, không tự suy ra chức vụ từ role Approver. Bổ sung bằng luồng Admin sửa hồ sơ và chủ thẻ xác nhận PIN.

## 2026-12-15 — Một chỗ kết nối, chọn đúng thẻ theo tài khoản

- Gỡ cả khung kết nối lặp ở Thẻ của tôi, không chỉ gỡ dropdown. Nút Kết nối phía trên gọi khung điều khiển ẩn rồi tự đóng sau kết quả; không còn Ẩn bảng thao tác/Xem kết nối hoặc hai cặp nút. Khung nhúng dùng chung cho đọc thẻ, cấp thẻ, đổi/khôi phục PIN, ký/hủy duyệt, nhận hạn mức và đồng ý hồ sơ không còn nút Kết nối/Ngắt kết nối riêng. PIN vẫn nhập trong iframe cục bộ, không chuyển sang React/backend.
- Bridge thêm `POST /card-console/connection/connect` với Card ID. Chỉ Approver, chỉ thẻ ACTIVE thuộc chính tài khoản đó theo backend. Tra chỉ mục ảnh thẻ bằng cả Card ID và owner_user_id, chọn ảnh rồi kiểm lại danh tính thực đọc qua APDU; sai thì ngắt kết nối vừa mở và báo lỗi. Không đoán ảnh theo tên, không đổi Card ID/PIN/khóa để làm hết lỗi. Thiếu chỉ mục không được mượn thẻ khác. Phiên khác giữ đầu đọc vẫn bị READER_BUSY.
- Chỉ mục `data/oracle-cards/catalog.json` chỉ bổ sung Card ID/chủ thẻ công khai đã đọc từ thẻ đang chọn; không lưu PIN, hồ sơ hoặc khóa riêng. Cá nhân hóa xong cập nhật chỉ mục. Đã đọc danh tính 14 ảnh cũ không nhập PIN, đối chiếu thẻ demo `92c3686f-78f4-41d3-ae56-63d332091ee3` với tài khoản approver và chọn lại ảnh original. Việc lập chỉ mục không thay nội dung applet/NVM.
- Các form nghiệp vụ dùng lại kết nối đã có. Riêng Admin chọn ảnh bằng Dùng thẻ này thì đọc danh tính luôn; không có thêm một bước kết nối lặp. Kết thúc thao tác vẫn xóa quyền PIN tạm thời theo cơ chế hiện có, không giải phóng đầu đọc. Sau khôi phục PIN, Admin ngắt kết nối chung trước khi bàn giao cho chủ thẻ.

## 2026-12-15 — F5 giữ đăng nhập và tự nhận đầu đọc Oracle

- Yêu cầu mới của người dùng thay quy tắc cũ “F5 đăng nhập lại”: web đăng nhập với `X-ReleasePass-Browser: 1`; backend đặt cookie host-only, HttpOnly, SameSite=Strict. Production bắt buộc Secure/HTTPS và cấu hình `BROWSER_SESSION_ORIGINS`. Không lưu mật khẩu/PIN/token vào localStorage, sessionStorage hoặc URL. Cookie không xác thực API nghiệp vụ.
- `POST /auth/session` kiểm cookie với bảng sessions hiện có, tài khoản còn hoạt động, chưa thu hồi, chưa hết hạn; trả lại cùng token và expires_at, không tạo phiên mới hoặc kéo dài hạn 8 giờ. Giữ nguyên session_id của challenge. Khôi phục yêu cầu header riêng và Origin trong danh sách cho phép. API nghiệp vụ tiếp tục chỉ nhận Bearer. Native/app/bridge login không yêu cầu cookie và không bị đổi hợp đồng trả về.
- Web chờ khôi phục trước khi điều hướng, giữ pathname/query/hash. Khi backend tạm mất kết nối, giữ URL và có Thử lại. Đăng xuất thu hồi phiên và xóa cookie; F5 sau đăng xuất không khôi phục. Xác thực PIN vẫn độc lập, không được suy ra từ cookie đăng nhập.
- Mock MSW dùng cookie HttpOnly riêng do Vite dev server cấp, chỉ trong mode mock; không đưa cơ chế mock vào build production. Đây là giả lập khôi phục đăng nhập, không phải lưu bền toàn bộ dữ liệu mock.
- Bỏ dropdown đầu đọc trên mọi flow nhúng và bảng điều khiển Oracle, kể cả web demo cũ. Chỉ tự nhận duy nhất reader có tiền tố `Oracle Java Card PCSC Reader`; không tìm thấy hoặc có nhiều reader Oracle thì dừng, không chọn nhầm JCIDE. Danh sách ảnh thẻ Oracle của Admin vẫn giữ: ảnh thẻ là dữ liệu/khóa của từng thẻ, khác với đầu đọc dùng chung.

## 7. Quyết định thiết kế đã chốt (ghi lại nguyên văn vào CONTRACT_DECISIONS.md ở phase B0)

Các điểm sau tài liệu gốc không định nghĩa; dùng đúng như dưới đây để web, `card_sim`, `runner_sim` khớp nhau. Khi có applet/bridge thật, đây là chỗ phải đối chiếu lại.

- **Descriptor quyết định**: JSON chuẩn hóa (khóa sắp xếp, không khoảng trắng, UTF-8, số lớn dạng string). Trường: `domain="releasepass.decision.v1"`, `action` (`RELEASE|ROLLBACK|REVOKE_APPROVAL`), `challenge_id`, `nonce` (32 byte hex), `request_id`, `revision`, `project_id`, `environment_id`, `device_id`, `artifact_id`, `artifact_sha256`, `package_name`, `version_code`, `certificate_sha256`, `base_deployment_id` (hoặc null), `approver_user_id`, `card_id`, `key_version`, `expires_at`. Bản mở rộng thêm `policy_hash`, `approval_group_id`, `comparison_version`. `descriptor_hash = SHA-256(descriptor_bytes)`.
- **Chữ ký thẻ**: ECDSA P-256/SHA-256 trên thông điệp `descriptor_hash (32 byte) || sign_counter (uint64 big-endian)`, `signature_hex` là DER hex. Backend xác minh bằng public key đúng `key_version` của thẻ và yêu cầu `sign_counter` > counter lớn nhất đã chấp nhận của thẻ.
- **Signing challenge**: gắn `session_id` của phiên tạo ra nó (đóng vai `login_digest`); GET/complete bằng phiên khác → 403 `CHALLENGE_SESSION_MISMATCH`. TTL 5 phút. Chỉ hoàn tất một lần.
- **Approval**: TTL mặc định 24 giờ. `effective` được tính lúc đọc: `status=ISSUED`, chưa hết hạn, approver còn active + role APPROVER, thẻ ACTIVE, khóa và PIN chưa hết hạn, request chưa đổi revision. Request đổi nội dung → approval cũ `INVALIDATED`.
- **Enrollment thẻ**: Admin tạo enrollment → backend sinh `card_id` + `nonce`. Complete gửi `public_key_hex` (SEC1 uncompressed) và `proof_signature_hex` (ký nonce) — chỉ cùng Admin đã tạo.
- **Runner API**: runner xác thực bằng `X-Runner-Token` (DB lưu hash; token trả rõ một lần). `commit` cần **cả** `X-Runner-Token` của runner được bind với device **và** Bearer token của đúng Operator đã prepare → đảm bảo "chạy bằng đúng người đã prepare" ở phía server.
  - `GET /runner/jobs/{deployment_id}/bundle` — bằng chứng approval/group, artifact_sha256, package, version_code, cert.
  - `GET /runner/jobs/{deployment_id}/artifact` — tải APK.
  - `POST /runner/jobs/{deployment_id}/commit` (K) — atomically: kiểm tra approval/group còn effective, project không frozen, device không bận → job `STARTED`, approval `CONSUMED`.
  - `POST /runner/jobs/{deployment_id}/report` (K) — `{result: SUCCEEDED|FAILED, installed_sha256, observed_version_code, message}`; chỉ từ STARTED/UNKNOWN.
- **Receipt archive**: `POST /cards/{card_id}/receipt-archives` (chủ thẻ, K) nhận lô tối đa 32 receipt đã ký từ thẻ; backend xác minh chữ ký từng receipt rồi lưu bền.
- **Đổi PIN**: `POST /cards/{card_id}/pin-events` (chủ thẻ, K) với bằng chứng ký của thẻ; cập nhật `pin_changed_at`, không reset counter.


## B0 — Nền tảng chung

- `GET /health` công khai và trả `{"status":"ok"}` khi ứng dụng phản hồi. Đây là kiểm tra tiến trình, chạy cả khi bảo trì hoặc PostgreSQL chưa sẵn sàng.
- `X-Correlation-ID` do client gửi được giữ nguyên nếu có đúng một giá trị dài 1–128 ký tự thuộc `A–Z a–z 0–9 . _ -`. Các trường hợp còn lại sinh UUID. Replay mang correlation ID của lần gọi hiện tại, còn audit giữ ID của mutation gốc.
- Scope của idempotency là định danh actor có namespace (`user:` hoặc `runner:`), method và mẫu route. Hash ràng buộc đường dẫn thực tế, query, Content-Type và SHA-256 của body nguyên byte. Router upload có thể truyền hash đã tính khi stream file. Key có 8–128 ký tự ASCII hiển thị và chỉ được gửi một lần.
- Router phải xác thực và kiểm tra quyền trước khi gọi `Idempotency.execute`. PostgreSQL advisory lock theo scope báo 409 khi có giao dịch đang xử lý. Service commit hiệu ứng và phản hồi 2xx trong cùng transaction. Lần gọi lỗi rollback và có thể thử lại. Phản hồi hữu hạn được lưu dạng mã hóa, gồm body, status và header nghiệp vụ.
- `AUDIT_KEY` là 32 byte biểu diễn bằng 64 ký tự hex. AES-GCM dùng nonce ngẫu nhiên 12 byte và dữ liệu xác thực riêng cho audit và replay. Chỉ ghi audit từ các trường nghiệp vụ đã chọn, loại bỏ password, token, PIN và private key. Giữ key ổn định giữa các lần khởi động để đọc được bản ghi cũ.
- Cờ bảo trì nằm trong một dòng PostgreSQL. Mỗi HTTP mutation giữ khóa chia sẻ đến khi xử lý xong. CLI lấy khóa độc quyền và chờ mutation đang chạy hoàn tất. Mutation bị chặn trả `Retry-After: 60`.
- Compose bind PostgreSQL vào loopback và dùng cấu hình cố định dành cho dev/test. Các test tích hợp chạy migration trong schema riêng của cơ sở dữ liệu `releasepass_test`.
- `NOT_FOUND` và `HTTP_ERROR` chuẩn hóa lỗi HTTP do router trả về. Lỗi bất ngờ trả `BACKEND_UNAVAILABLE` và chỉ log loại ngoại lệ cùng correlation ID.


## B1 — Tài khoản và dự án

- Tên đăng nhập phân biệt hoa thường. Rate limit dùng IP của kết nối nhận được và khóa dòng PostgreSQL theo cặp tên đăng nhập và IP. Năm lần sai đầu trả 401, lần tiếp theo trong cửa sổ 15 phút trả 429. Đăng nhập thành công xóa bộ đếm.
- API quản trị B1 giữ payload theo mục 4 của kiến trúc. Vô hiệu hóa khóa dòng user và thu hồi các phiên trong cùng giao dịch. Danh sách thành viên bỏ qua tài khoản đã vô hiệu hóa.

## B2 — APK và thiết bị

- Phiên bản APK policy bắt đầu ở 1. Cập nhật chính sách hiện có yêu cầu expected_version. Mỗi môi trường có tên duy nhất trong dự án, mỗi serial là duy nhất trong một môi trường.
- Kho dùng tệp cùng thư mục để đổi tên atomically trước khi commit metadata. Một lần tải cùng SHA-256 trong cùng dự án trả bản ghi hiện có sau khi kiểm tra policy. Nếu PostgreSQL rollback sau khi đổi tên thì tệp mồ côi được giữ để tái sử dụng theo hash. Nếu tệp theo hash đã tồn tại thì giữ nguyên tệp đó và bỏ tệp tạm, tránh lỗi ghi đè trên Windows khi tệp đang được tải xuống.
- Runner tạo bởi seed-dev có token ngẫu nhiên và chỉ giữ hash. Dùng rotate-token để cấp token cho máy runner khi cần chạy thử.
- Androguard đọc metadata APK. B10 bổ sung xác minh chữ ký toàn file trước khi áp dụng policy.

## Khác với hợp đồng tạm của web

- Runner trả thêm version tại GET /runners, POST /runners, disable và rotate-token để client có thể gửi expected_version. Các phản hồi danh sách không có token.
- Tạo challenge duyệt v1 cũng yêu cầu comparison_version và comparison_ack từ B8. Complete RELEASE/ROLLBACK thêm quota_receipt từ B9. Các simulator dùng payload mới.
- Các mutation cũ như disable user, revoke thẻ, gán runner hoặc mark-unknown giữ payload nghiệp vụ của WEB_ARCHITECTURE.md và kiểm tra trạng thái dưới khóa dòng. Các mutation mở rộng có expected_version khi tài nguyên công bố phiên bản.


## B3 — Yêu cầu và rollback

- Revision bắt đầu ở 1, tăng khi sửa bản nháp hoặc resubmit. Submit, withdraw và reject xác thực revision hiện tại và ghi lần chuyển trạng thái trong request_events.
- Bản nền rollback là lượt SUCCEEDED gần nhất theo finished_at trên cùng thiết bị. Dùng id để phân thứ tự khi trùng thời gian. Từ chối khi target là bản hiện hành hoặc bản nền thay đổi trước submit. Model deployment có từ B3 để truy vấn rollback và khóa thiết bị, còn API chạy job thuộc B6.
- Kiểm tra approval còn hiệu lực và invalidation khi resubmit sẽ nối vào B5, khi backend bắt đầu phát hành approval.


## B4 — Registry thẻ

- Enrollment có TTL 5 phút. Chữ ký enrollment là ECDSA P-256/SHA-256 trên 32 byte nonce. Hạn khóa và PIN tính từ enrollment. Chính sách mới áp dụng cho kỳ tiếp theo, giữ nguyên hạn hiện tại.
- Biên nhận dùng thông điệp descriptor_hash || counter uint64 big-endian. Lưu một biên nhận mỗi cặp card_id/counter và đối chiếu nội dung khi nhận lại. Archive không cập nhật counter ký đã chấp nhận.
- PIN event ký SHA-256 của JSON chuẩn hóa {domain: releasepass.card.pin-event.v1, card_id, key_version} nối counter uint64 big-endian. Counter phải tăng. Revocation sync ký hash JSON chuẩn hóa {domain: releasepass.card.revocation-sync.v1, card_id, key_version, expected_version}.
- Hồ sơ chưa đồng bộ hiển thị username và UUID tài khoản làm giá trị mặc định, synced_at là null. Card trả thêm version để client gửi expected_version cho revocation-sync.


## B5 — Challenge và approval

- Idempotency cho challenge có scope bổ sung session ID để replay chỉ trả dữ liệu của phiên đã tạo challenge. Cùng key và proof sau khi commit trả lại phản hồi ban đầu. Key mới trên challenge đã hoàn tất bị từ chối.
- Approval hết hạn hiển thị EXPIRED khi đọc. Revision mới vô hiệu hóa các approval ISSUED của vòng cũ sau khi kiểm tra approval hiện tại không còn hiệu lực.

## B6 — Triển khai và lịch sử

- Timeout mặc định 900 giây. Khi quá hạn, API đọc hiển thị UNKNOWN và watchdog ghi trạng thái cùng audit. STARTED/UNKNOWN giữ thiết bị cho đến khi runner báo kết quả. Runner report SUCCEEDED phải có đúng SHA-256 và version code. CSV chứa các cột deployment_id, request_id, status, installed_sha256 và observed_version_code.
- Runner simulator lưu key commit/report và dữ liệu cần thiết để đối soát cùng deployment. Bundle nhóm trả danh sách approval của các thành viên ngoài approval_group.
- Disable runner bị từ chối bằng 409 DEVICE_BUSY khi runner còn job STARTED/UNKNOWN, vì runner bị disable không thể report và thiết bị sẽ bị khóa vĩnh viễn. Khi token bị lộ, dùng rotate-token để cắt token cũ mà vẫn đối soát được. Disable hủy các job PREPARED của runner (CANCELLED) để thiết bị có thể gán runner khác.

## B7 — Duyệt đôi và khóa phát hành

- Dùng /v2 cho create/update/rollback, tạo challenge cho vòng có group và prepare bằng approval_group_id. Các route đọc và submit/reject/resubmit dùng chung. Vòng v2 chụp policy_version, approver_ids, revision và số người cần ký khi submit. Cập nhật policy vô hiệu hóa các vòng chưa dùng trong dự án.
- Freeze và commit lấy cùng khóa dòng project. Freeze vô hiệu hóa vòng chưa dùng và hủy PREPARED. Báo cáo STARTED/UNKNOWN và thao tác bảo vệ thẻ tiếp tục chạy. Unfreeze chỉ cho bắt đầu vòng mới.

## B8 — So sánh và kiểm chứng

- Bản nền lấy từ deployment SUCCEEDED hiện hành. Báo cáo thành công cập nhật con trỏ thiết bị trong cùng transaction. Dữ liệu cũ chưa có con trỏ dùng lịch sử SUCCEEDED.
- comparison_version là SHA-256 của JSON chuẩn gồm base_deployment_id, artifact_sha256, request_id, revision và apk policy version. Tạo challenge duyệt ở v1 và v2 yêu cầu comparison_version và comparison_ack. Descriptor thêm comparison_version; approval thiếu version hoặc bản nền đã đổi phải ký lại.
- POST verification-tests chỉ dùng dev/lab. Hash bản sao được tính khi stream và kết quả can_deploy luôn false. APK gốc giữ nguyên.

## B9 — Hồ sơ và hạn mức

- Đồng bộ hồ sơ qua PUT /me/profile và ảnh raw qua PUT /me/profile/photo?expected_version=... với Idempotency-Key. JPEG/PNG ảnh đơn giới hạn 32 KiB và 256 px. Backend tái mã hóa từ pixel để loại metadata rồi mã hóa AES-GCM trước khi lưu. employee_code và card_id lấy từ server.
- POST /quota-grants/{id}/claim ràng buộc chủ thẻ/card_id. Ticket chứa domain releasepass.quota.grant-ticket.v1, grant_id, operation_id, card_id, owner_id, key_version, amount, balance_before, counter_before, nonce, issued_at và expires_at. Backend ký ECDSA P-256/SHA-256 trên SHA-256 JSON chuẩn hóa của ticket. Private key ký ticket được dẫn xuất theo domain từ AUDIT_KEY. Simulator lưu public key ticket của lần nhận đầu tiên để đối chiếu những lần sau.
- POST /quota-grants/{id}/complete nhận receipt dưới domain releasepass.quota.grant-receipt.v1. Receipt ký canonical JSON gồm domain, card_id, descriptor_hash (ticket_hash), operation_id, key_version, sign_counter, balance_before và balance_after. Khóa dòng thẻ và grant giữ nguyên operation cho đến khi có receipt. Sau expiry của ticket, CLAIMING hiển thị PENDING_RECONCILIATION và vẫn nhận proof của operation gốc.
- Complete challenge RELEASE/ROLLBACK nhận quota_receipt cùng chữ ký quyết định. Receipt dùng cùng trường với grant nhưng domain releasepass.quota.spend-receipt.v1, operation_id là challenge_id và descriptor_hash là hash đã ký. TTL/phiên hết hạn có thể nộp receipt cũ qua POST /signing-challenges/{id}/quota-reconcile để cập nhật ledger mà không phát hành approval. Cùng response retry dùng cùng Idempotency-Key, không cập nhật số dư lần hai. Ledger dự án bỏ balance_before/balance_after.

## B10 — Hardening và khôi phục

- Upload APK xác minh chữ ký toàn file v2/v3 và một certificate thống nhất giữa các scheme được hỗ trợ. APK chỉ có JAR/v1, v3.1 hoặc sử dụng signing-key rotation cần định dạng khác được kiểm chứng trước khi nhận. Cách tính digest theo [đặc tả AOSP v2](https://source.android.com/docs/security/features/apksigning/v2) và [AOSP v3](https://source.android.com/docs/security/features/apksigning/v3).
- Xác thực API được kiểm tra trực tiếp trên các route đã đăng ký. OpenAPI mô tả Bearer và X-Runner-Token đồng thời cho commit. Route docs mặc định không phục vụ qua API; hợp đồng xuất thành file trong repo.
- Backend theo dõi quyết định ký chưa archive để chặn lượt thứ 33. Counter acceptance có khóa theo thẻ và bản ghi duy nhất mỗi card/counter. Receipt tới muộn có thể dùng counter chưa chấp nhận, miễn lớn hơn counter lúc cấp challenge/ticket và ngưỡng khi nâng schema. Counter lớn nhất không lùi.
- Backup đặt maintenance để chờ mutation đang chạy, lưu custom dump, APK theo hash và cấu hình không bí mật. Restore cùng Alembic revision/khóa audit thu hồi phiên đã backup, vô hiệu hóa lượt chưa dùng và bật cờ đối soát. Admin xác nhận có lý do sau khi đối chiếu counter và quota với thẻ. Chạy thử restore bằng -WhatIf trước khi nhập lại database.

## 3 role

| Mục | Quyết định | Tham chiếu |
| --- | --- | --- |
| 3.4 | Prepare yêu cầu Approver của dự án, khác requester (vi phạm trả 403 `SELF_DEPLOY_FORBIDDEN`). Approval/group còn hiệu lực, dự án không khóa phát hành và không có đối soát hạn mức đang treo. Người prepare có thể khác người ký. | [§ 3, luật 4](ROLE_SPEC_3.md#3-luật-chặn-bắt-buộc-backend-kiểm-kể-cả-gọi-http-trực-tiếp) |
| 3.5 | Commit cần token của runner được bind với thiết bị và Bearer của đúng người prepare. Sai người trả 403 `PREPARER_MISMATCH`, mất role trả 403 `FORBIDDEN`. Người prepare phải còn active và commit kiểm lại mọi điều kiện của prepare. | [§ 3, luật 5](ROLE_SPEC_3.md#3-luật-chặn-bắt-buộc-backend-kiểm-kể-cả-gọi-http-trực-tiếp) |
| 3.7 | Admin mở phiên sửa định danh/ảnh với challenge chứa hash nội dung mới. Chủ thẻ đã đăng nhập xác nhận PIN trong frame bridge để thẻ ký. Backend xác minh chữ ký trước khi áp dụng. Challenge gắn phiên chủ thẻ lúc hoàn tất, dùng một lần, TTL 10 phút. Mã nhân viên bất biến. | [§ 3.7](ROLE_SPEC_3.md#37-sửa-hồ-sơ-thẻ-có-đồng-ý-của-chủ-thẻ-qđ) |
| 4 | Migration `0013_three_roles` chuyển `OPERATOR` thành `APPROVER` cùng dự án, bỏ qua nếu đã có membership đích. Xóa `AUDITOR` và ghi `membership.legacy_role_removed` cho từng dòng gồm user, project và role cũ. Giữ job `PREPARED`, áp dụng guard mới khi commit. Thay kiểu enum bằng kiểu chỉ có `DEVELOPER`, `APPROVER`. Downgrade chỉ khôi phục kiểu enum, ghi rõ giới hạn trong docstring migration. | [§ 4](ROLE_SPEC_3.md#4-chuyển-dữ-liệu-từ-mô-hình-4-role-qđ) |
| 8 | Web nhúng iframe bridge tại `http://127.0.0.1:8766/frame/<flow>?op=<operation_id>&theme=releasepass`. URL chỉ dùng ID thao tác do backend cấp cùng flow và theme. PIN, token và APDU nhạy cảm ở bridge. Web kiểm origin chính xác cho `postMessage` v1 rồi đọc lại backend khi nhận `completed` hoặc `unknown`. Dev/test dùng frame MSW cùng giao thức, còn `card_sim` hoàn tất thao tác qua HTTP ở phía backend. Cần nhóm bridge xác nhận. | [§ 8](ROLE_SPEC_3.md#8-bridge-và-frame-pin-cục-bộ-qđ-cần-nhóm-bridge-xác-nhận) |
| 3.4–3.5 (BE2) | Prepare và runner commit ngoài cờ đối soát toàn cục còn chặn `QUOTA_RECONCILIATION_REQUIRED` khi thẻ của bất kỳ approval nào trong lượt duyệt còn giao dịch hạn mức chờ đối soát. Người prepare mất active/APPROVER sau khi khóa dòng → 403 `FORBIDDEN`. | `app/services/quota.py::require_reconciled`, `app/security/policy.py` |

### BE4 — Phiên sửa hồ sơ và số liệu công việc

- Tạo phiên qua `POST /cards/{card_id}/profile-changes` với `Idempotency-Key` và JSON gồm `fields` và/hoặc `photo`. Khi gửi `fields`, gửi đủ `display_name`, `email`, `department`, `job_title`. Ba trường sau có thể là `null` để xóa giá trị. `photo` gồm `content_type` và `data_base64` chuẩn. Ảnh đơn JPEG/PNG tối đa 32 KiB trước và sau tối ưu, cạnh tối đa 256 px, được tái mã hóa từ pixel và mã hóa AES-GCM khi lưu. Bỏ qua phần nào thì giữ giá trị hiện hành của phần đó. `employee_code` ngoài schema.
- `content_hash` là SHA-256 hex chữ thường của JSON chuẩn hóa `{fields,photo}`. Mỗi phần vắng mặt có giá trị `null`. Khi có ảnh, `photo` trong nội dung băm gồm `content_type` và `sha256` hex của ảnh sau tối ưu. Response trả hai phần này để bridge hiển thị và đối chiếu nội dung.
- `descriptor` gồm `domain` với giá trị `releasepass.profile_change.v1`, `card_id`, `key_version` (int), `content_hash`, `nonce` (32 byte hex), `expires_at` (epoch giây) và `owner_user_id`. Dùng cùng quy tắc JSON chuẩn hóa với descriptor quyết định ở mục 7. `descriptor_hash` là SHA-256 hex chữ thường của JSON đó. Complete nhận `{key_version,sign_counter,signature_hex}` và xác minh ECDSA P-256/SHA-256 trên `bytes.fromhex(descriptor_hash) || uint64_be(sign_counter)`. Counter là chuỗi thập phân, chữ ký là DER hex.
- Phiên chờ 600 giây và hiển thị `EXPIRED` khi đã tới hạn. Complete do chủ thẻ đăng nhập thực hiện và ghi ID phiên đăng nhập dùng để hoàn tất. Khóa dòng thẻ và phiên sửa, kiểm lại `profile_version` tại lúc tạo để một chữ ký cũ không ghi đè hồ sơ đã cập nhật. Cùng `Idempotency-Key` và cùng request trả kết quả đã lưu. Gửi lại proof đã dùng với key mới trả `409 PROFILE_CHANGE_INVALID`.
- `GET /cards` dành cho Admin, tìm theo tên đăng nhập hoặc tên hiển thị hồ sơ, không phân biệt hoa thường. Tên hiển thị mặc định là tên đăng nhập khi chưa có hồ sơ. Chủ thẻ đọc thẻ theo ID. `GET /quota-grants` trả `{items,total,limit,offset}`. `GET /me/quota-grants` trả mảng theo chủ sở hữu, kể cả khoản cấp trên thẻ cũ. Hai danh sách dùng trạng thái tại thời điểm đọc để lọc và trả kết quả.
- `GET /projects/{project_id}/work-summary` trả `assigned_to_me_pending`, `my_requests_by_status`, `deployments.{started,unknown}` và `card_warnings.{key,pin}`. Hàng chờ tính yêu cầu đang chờ hoặc duyệt một phần, được giao cho Approver gọi API và chưa có chữ ký của họ trong revision hiện tại. Thống kê yêu cầu của mình và job chỉ xét dự án được chọn. Cảnh báo dùng thẻ ACTIVE của người gọi, tính cả hết hạn và sắp hết hạn trong 30 ngày cho khóa hoặc 14 ngày cho PIN.
| 2 dòng 16 (review BE4) | `PUT /me/profile` của chủ thẻ chỉ đổi `email`; gửi `display_name`, `department`, `job_title` khác giá trị hiện có → 403 `FORBIDDEN`. Định danh/ảnh chỉ đổi qua phiên sửa hồ sơ của Admin có chữ ký thẻ (§3.7). Giữ nguyên shape body để web cũ không vỡ. | `app/routers/profile.py::sync_profile`, `tests/test_be4.py::test_owner_can_only_change_contact_email` |

## Câu hỏi mở


## Native Oracle V3 — 11/12/2026

- `/me/cards` trả chỉ thẻ của người đăng nhập; `/cards` giữ quyền quản trị. Dùng cho dashboard, trang thẻ cá nhân và chọn thẻ ký. Mock phải áp dụng cùng quyền.
- Web gửi Bearer trong RAM tới đúng iframe loopback sau ready handshake; không dùng URL/storage để chuyển phiên, không gửi PIN sang React/backend. API cục bộ vẫn kiểm origin và quyền ở backend.
- Oracle V3 dùng descriptor TLV và signing input/biên nhận native; adapter trả cùng metadata bản phát hành cho web đối chiếu. Backend phân biệt card native và generic simulator, không xác minh TLV bằng công thức JSON của simulator.
- Hồ sơ native: Admin tạo ProfileChange như API main; chủ thẻ chuẩn bị qua `/oracle/profile-changes/{id}/prepare`, xác thực PIN/ECC, nhận grant ràng buộc đúng payload, ghi/đọc lại, hoàn tất bằng proof mới gắn phiên. Luồng proof native không giả làm SignedCounter của generic simulator và không tự tăng sign_counter.
- Native runner nhận điều phối tại `/card-console/runner/{id}/run`; Approver khác requester, đúng preparer. Runner token giữ trên laptop. Chữ ký, SHA-256 APK, baseline, freeze, quorum và hiệu lực approval được kiểm tra lại trước commit/cài.
- NVM giữ applet/khóa cũ; không reinstall CAP khi restart. DB legacy `0017` và main có revision trùng số nhưng khác schema: không stamp/upgrade mù. Thử chuyển trên clone và đối chiếu toàn bộ dữ liệu trước bước riêng với DB gốc.

## 2026-12-14 — Trạng thái dịch vụ thẻ, Tổng quan Admin và tải dữ liệu web

- `GET /admin/overview` dành riêng Admin: đếm toàn hệ thống tại DB, tối đa 5 sự kiện audit chỉ gồm metadata; cảnh báo PIN/khóa đã hết hạn hoặc đến hạn trong 14 ngày. Chỉ xét khóa hiện tại và thẻ ACTIVE, mỗi Approver chưa có thẻ được đếm một lần dù tham gia nhiều dự án.
- Bridge bổ sung frame chỉ đọc `/frame/status` và endpoint cùng origin `/card-console/status`. Web nhận trạng thái qua postMessage kiểm origin/source/version/flow/operation_id, truyền phiên trong bộ nhớ sau handshake. Frame quan sát không kết nối/ngắt kết nối và không gửi APDU; không giải phóng thẻ khi đóng. Đầu đọc “Đã nhận diện” là có trong danh sách Windows PC/SC; “Đã kết nối” là bridge đang giữ kết nối của cùng phiên, không có nghĩa đã xác thực PIN. Phiên khác giữ đầu đọc hiển thị đang sử dụng.
- Thăm dò 10 giây khi trang hiện; phản hồi lỗi/không phản hồi được phản ánh trên chip. Không dùng trạng thái minh họa trong chế độ backend thật. Chỉ Admin và người có role Approver quan sát dịch vụ thẻ.
- Cache chỉ trong bộ nhớ: dữ liệu đọc thông thường 15 giây, danh mục 30 giây; kiểm quyền, thẻ, khóa kiểm soát phát hành, xác minh và quyết định luôn được đọc mới khi vào. Chuyển dự án dùng query key của dự án, không vô hiệu hóa hàng loạt cả hai dự án. Logout hủy truy vấn và xóa cache; backend vẫn kiểm tra quyền/trạng thái tại mọi thao tác.
- Tổng quan Admin không có nút tạo nhanh. Số liệu toàn hệ thống và giám sát dự án được trình bày riêng. Menu Đổi PIN/Biên nhận được giữ cùng trục và chiều rộng với các mục thẻ cá nhân khác.

## 2026-12-14 — Quản lý tài khoản và bố cục thẻ

- Tài khoản được xóa mềm bằng `users.archived_at` (migration 0017), giữ nguyên ID/tên và quan hệ lịch sử. User archive luôn inactive, mọi phiên bị thu hồi, thẻ ACTIVE chuyển REVOKED tại backend; không tự xóa ảnh Oracle. Danh sách mặc định bỏ archived; `archived=true` xem riêng tài khoản đã xóa.
- Admin đặt lại mật khẩu tài khoản khác qua endpoint idempotent, băm Argon2id, thu hồi toàn bộ phiên người dùng, audit chỉ lý do. Dấu vết request reset trong idempotency dùng HMAC với khóa audit để tránh lưu dấu băm mật khẩu dễ dò từ raw body. Không hỗ trợ đọc mật khẩu/PIN. Không thêm APDU reset PIN; cấp lại PIN do quên/khóa là thay thẻ sau thu hồi, giữ lịch sử thẻ cũ.
- Chỉ Admin có Tổng quan; người dùng nghiệp vụ vào màn làm việc theo vai trò/dự án. Thẻ của tôi dùng hình thẻ với dữ liệu đồng bộ thực tế, nhóm kết nối và bảo mật riêng; các tab con không lặp ở sidebar. Chỉ còn một chip dịch vụ thẻ toàn cục, không gán Backend/Bridge sẵn sàng từ trạng thái trang cá nhân.

## 2026-12-14 — Applet PIN recovery, bỏ chip và tài khoản riêng

Thiết kế chi tiết ở `docs/PIN_RECOVERY.md`. Thêm capsule record keys, bảo vệ bằng AES-CBC/CMAC với domain recovery độc lập từ bí mật riêng mỗi thẻ; không lưu PIN có thể đọc được hoặc xuất record keys qua APDU. Vé authority chỉ phát cho Admin, ràng buộc nonce/generation/CardId/UserId/keyVersion/commitment HMAC từ applet, không lưu hash trực tiếp của PIN trong backend. Mã hóa lại bank và capsule rồi atomically chuyển con trỏ cùng OwnerPIN.update; ký receipt để backend đối chiếu. Reset không đổi khóa ký/counter/hạn mức, nhưng vô hiệu hóa các phiên thẻ và duyệt/challenge đang chờ.

Chỉ thẻ có capabilities[11]=1 hỗ trợ. Các slot cũ giữ CAP/NVM nguyên trạng; tạo thẻ mới ưu tiên `build/card-recovery`. Không tuyên bố nâng applet tại chỗ cho các thẻ cũ. Thời gian thẻ dựa trên watermark/challenge, không có đồng hồ thời gian thực. Trường hợp mất phản hồi có replay receipt từ digest vé cuối, cùng generation và cùng phiên Admin; không reset lần nữa.

Theo yêu cầu UI mới, loại chip Dịch vụ thẻ khỏi layout và dừng observer iframe. Giữ endpoint quan sát cho công cụ chẩn đoán, không fetch định kỳ trong web. Mục kỹ thuật trên trang cá nhân bị loại. Tài khoản `/account` thay modal thông tin ít dữ liệu; menu góc phải chỉ còn đăng xuất. Tách bundle theo trang và Suspense trong Outlet để giữ sidebar/header trong lúc tải mô-đun; kết quả bản build đầu tiên giảm main bundle từ 605.18 kB xuống 400.65 kB (gzip 181.61 → 127.28 kB), không đồng nghĩa toàn bộ mã của hệ thống biến mất.

## 2026-12-14 — Kết nối đầu đọc thuộc phiên đăng nhập, PIN thuộc phiên xác thực

- Theo yêu cầu người dùng, kết nối Oracle PC/SC được giữ xuyên trang/tab và sau khi hoàn tất nghiệp vụ; chỉ giải phóng chủ động khi bấm Ngắt kết nối hoặc đăng xuất/kết thúc phiên đăng nhập. Đóng một khung thao tác không phải ngắt đầu đọc. Khi đổi ảnh thẻ hoặc thiết bị/simulator mất kết nối thì trạng thái phải được đọc lại, không giả kết nối còn sống.
- Áp dụng riêng cho bridge native có console (`persistent_connections=True`). Bridge cũ không có console giữ hành vi tương thích. Kết thúc thao tác hoặc hết TTL xác thực 300 giây gửi APDU LOGOUT `80 21` để xóa trạng thái PIN/khóa RAM và card-session token, giữ handle đầu đọc. Đổi PIN vẫn kết thúc xác thực cũ, không kéo dài quyền ký vô hạn. Quyền backend, kiểm chủ thẻ, fingerprint, challenge và PIN của từng nghiệp vụ tiếp tục được kiểm tra.
- `/frame/session` sống cùng Workspace đăng nhập, không sống cùng trang con. Khung chỉ giữ token trong bộ nhớ sau handshake kiểm origin/source/version/flow/operation_id. Nó đọc trạng thái cùng phiên qua `/card-console/connection/status`, không mở đầu đọc và không tự gửi PIN. Khi đóng phiên, `pagehide` gọi release; release chỉ đóng đầu đọc có cùng digest token, không được giải phóng kết nối của phiên khác. Web chỉ nhận định danh/trạng thái, không nhận PIN hoặc token nội bộ bridge.
- `/card-console/end-operation` xóa xác thực mà giữ kết nối. `/card-console/release` giải phóng kết nối. Các endpoint nội bộ loopback có kiểm Host/Origin; trạng thái định danh chỉ trả cho phiên đang giữ đầu đọc. Chỉ có một phiên giữ đầu đọc tại một thời điểm; bàn giao Admin → Approver phải ngắt/đăng xuất trước.
- Đổi PIN chỉ hiện PIN hiện tại, PIN mới, xác nhận và thông báo kết quả. Không chọn đầu đọc, không kết nối/ngắt kết nối hay xem APDU trong tab này. Nó dùng kết nối đã có và đối chiếu Card ID; chưa kết nối/sai chủ thẻ thì không hiện form ghi. Quản lý kết nối nằm ở Thẻ của tôi.

## Tạo tài khoản tối giản, nội dung ngắn và cập nhật nóng

- Tạo tài khoản dùng modal giữa màn hình: Tên đăng nhập, Mật khẩu, Nhập lại mật khẩu, Hủy và Tạo tài khoản. Chỉ gửi username/password theo API hiện có; confirmation kiểm tra tại web. Không tự gán Admin, dự án, vai trò hoặc thẻ. Sau phản hồi thành công có Đóng và Gán vào dự án. Mật khẩu được che mặc định, có nút hiện/ẩn, tự che sau 10 giây; xóa cả hai ô trước khi gửi và khi đóng form, kể cả ô đang hiện dạng text. Khi có lỗi giữ tên tài khoản, focus trường lỗi, hiển thị correlation ID; tránh tạo trùng bằng khóa gửi đang chạy.
- Theo yêu cầu người dùng, bỏ các đoạn giải thích/hướng dẫn dài và nội dung kỹ thuật dư ở trang thẻ, hồ sơ, tài khoản, audit, lịch sử, bằng chứng, cấp thẻ, khôi phục tài khoản và triển khai. Giữ dữ liệu/trạng thái thực, nhãn nhập liệu, xác nhận hành động và lỗi/thành công. Thay đổi chỉ nội dung UI; không gỡ nghiệp vụ đổi PIN/xóa tài khoản/triển khai.
- Trong dev, token và expiresAt dùng một object bộ nhớ được Vite HMR giữ lại. AuthProvider remount do Fast Refresh dùng lại phiên chưa hết hạn; logout/401 xóa cả token và hạn phiên. Không ghi cookie/localStorage/sessionStorage, không tự đăng nhập bằng mật khẩu đã lưu. Đã kiểm chứng hot-update AccountPage và AuthProvider không đổi document hoặc route, vẫn đăng nhập. Hard reload/F5 hoặc khởi động lại server gây full reload vẫn mất phiên theo thiết kế chỉ giữ trong bộ nhớ; muốn giữ cả F5 cần cơ chế phiên/refresh phía backend riêng, không tuyên bố đã có.


## 15/12/2026 — Card ID serial và wizard ký duyệt

- Theo yêu cầu người dùng, Card ID mới tự cấp `RP-YYYY{A-Z}-0001..9999`, năm theo UTC+7. Đây là ID thực, không alias của UUID. Giữ UUID đã phát hành để không sửa bằng chứng/chữ ký. Wire vẫn 16 byte: ASCII 13 + NUL 3 hoặc UUID cũ 16. Backend 8001 là nguồn cấp; hệ thống cũ 8000 không phải nguồn phát hành cho web/app hiện hành.
- Counter PostgreSQL cùng transaction enrollment, hết dải trả 409, không reset khi thu hồi/hết hạn; migration 0019 không có downgrade phá counter. Backup phải bao gồm counter và đối soát sau phục hồi. Chi tiết CARD_SERIALS.md.
- Ký duyệt dùng wizard4 bước; không hiển thị đồng thời so sánh, descriptor, PIN và kết quả. Bước tiếp theo chỉ mở sau kiểm tra hiện có; quay về so sánh hủy xác nhận/challenge UI; quay từ PIN về nội dung giữ challenge chưa hết hạn. Lỗi/revision/comparison stale/expiry buộc xem lại. Các kiểm chứng backend vẫn giữ nguyên.


## 15/12/2026 — Tóm tắt APK ở màn ký, từ chối trong footer

- Người dùng đã duyệt ảnh mẫu. Màn ký giữ bản tóm tắt cũ → mới; bảng chi tiết chỉ ở `/requests/:id/compare`, truy cập qua Xem so sánh chi tiết. Không đưa đầy đủ hash/ID vào cả hai nơi. Tóm tắt sử dụng dữ liệu Comparison hiện có, không tạo số liệu giả hoặc suy ra chữ ký ECDSA hợp lệ từ việc chứng chỉ APK trùng.
- Giữ mọi kiểm tra challenge, revision, comparison_version, descriptor, card owner, hết hạn và backend reconciliation trước khi cho ký/triển khai. Mở chi tiết và quay lại phải xác nhận APK lại.
- Footer ký gồm Quay lại và nhóm Từ chối/Tiếp tục; lý do bắt buộc, mutation và idempotency không đổi. Dialog dùng chung với các quyết định cần lý do được căn giữa, hỗ trợ bàn phím và ngăn đóng/gửi lặp khi pending.


## 15/12/2026 — Đồng bộ Nội dung ký và PIN theo ảnh đã duyệt

- Bước Nội dung ký dùng package từ descriptor và sáu giá trị chính: thao tác, phiên bản, môi trường, thiết bị, người duyệt, hạn phiên. Dữ liệu kiểm tra với request/comparison trước khi chuyển bước; không thêm JSON kỹ thuật/UUID vào thẻ nội dung.
- PIN và nút Ký duyệt nằm hoàn toàn trong iframe loopback của bridge. React chỉ hiển thị tên chủ thẻ/Card ID/trạng thái kết nối đã được đối chiếu; không có input PIN trong React. Các nút Quay lại/Từ chối ở footer iframe chỉ gửi `releasepass.bridge.action` với action `back|reject`, version, flow và operation_id. Host kiểm origin, source, phiên bản, flow, operation_id và allowlist; callback không nhận payload PIN/token. Từ chối vẫn đi qua mutation/role/revision/idempotency hiện có.
- Iframe chỉ hiện form ký cho Card ID đúng challenge và user_id đúng tài khoản đã xác thực ở auth/context. Endpoint context native trả card_id/descriptor_hex, không có JSON descriptor; không dựa vào trường giả định.
- PIN sai hiện lượt còn lại từ thẻ/phản hồi thực, không tự đếm ở frontend. PIN_FORMAT_INVALID không gọi APDU. Sai lần ba khóa input/nút ký và báo khóa; mọi lần gửi hoặc bấm quay lại/từ chối đều xóa PIN, kể cả khi đã bật mắt hiện PIN. Phím Enter trên nút mắt chỉ đổi hiển thị, không gửi ký. Không thay đổi bộ đếm, khóa, mã hóa hay chính sách applet.
- Kết quả từ chối chỉ hiện khi request backend chuyển REJECTED; không có phê duyệt/điều kiện triển khai giả. Ký thành công vẫn cần đọc lại và đối chiếu bằng chứng backend.


## 15/12/2026 — Kết quả wizard lấy bằng chứng backend làm nguồn xác nhận

- Không thay đổi hợp đồng API. Bước Kết quả dùng GET verification và device deployments hiện có, polling khi trang hiển thị; không suy ra thành công từ thông báo iframe hoặc việc xuất hiện một approval.
- Chỉ công bố chữ ký hợp lệ sau verification thành công, signature_valid=true và evidence khớp chính xác lượt ký/phiên bản yêu cầu/chủ thẻ. Metadata phiên bản lấy từ bản APK khớp evidence; nếu đề nghị đã đổi thì không trình bày bản mới như bản đã ký.
- Điều kiện triển khai vẫn cần canPrepare, approval hiện hành chưa hết hạn, vòng duyệt đúng request/revision, request APPROVED, verification.can_deploy, release control không khóa/bảo trì và thiết bị có runner, không có job STARTED/UNKNOWN. Lỗi truy vấn chặn hành động kể cả khi cache còn dữ liệu cũ.
- Chữ ký có thể đúng nhưng lượt duyệt không còn khả dụng. Hiển thị riêng Chữ ký hợp lệ và Chưa đủ điều kiện triển khai; các approval REVOKED/CONSUMED/EXPIRED/INVALIDATED có tiêu đề tương ứng. REJECTED là quyết định từ chối, không phải kết quả ký hoặc triển khai thành công.
- Trang kết quả chỉ chứa thao tác xem bằng chứng/chuẩn bị triển khai hoặc đọc lại; từ chối có đường quay về hàng chờ. Quản lý/hủy lượt duyệt giữ ở Chi tiết yêu cầu, tuân thủ quyền và xác thực hiện có.


## Thẻ Developer và Oracle đa phiên

- Tách `is_cardholder`/`require_cardholder` khỏi `require_approver_card`: quyền dùng thẻ cá nhân cho Developer/Approver, quyền nghiệp vụ Approver vẫn kiểm riêng cả REST và console. Native quota claim vẫn yêu cầu Approver.
- Card ID vẫn được cấp trong giao dịch enrollment bằng `card_serial_counters`; tạo tài khoản đơn thuần chưa tạo thẻ. Một thẻ ACTIVE/tài khoản được khóa ở DB, không nhân bản khóa/NVM. Không thay ID của thẻ đang tồn tại.
- `RuntimePool` quản lý một child bridge và VM SDK cho mỗi ảnh mới; không chuyển tất cả ảnh qua cổng 9025 nữa. Port được cấp khi tạo slot, lưu catalog, tái dùng khi restart; port bị chiếm thì báo lỗi, không kết nối nhầm process. 8766 là cổng HTTP chung, không phải VM port.
- Login bearer chỉ được băm để định tuyến trong RAM. Mỗi child có state/transport/APDU lock riêng, kiểm ownership qua backend và đọc lại Card ID thật sau kết nối. Admin chọn ảnh trống theo phiên riêng, ghi nhận catalog theo đúng slot của phiên. Logout/disconnect chỉ nhả thẻ thuộc phiên đó. Không tự chiếm thẻ đang có phiên khác.
- Chạy VM lười khi chọn/kết nối; đóng bridge sẽ đóng các VM con sau ngắt APDU. Không sao chép NVM cũ sang tài khoản mới. Thẻ ban đầu tiếp tục dùng PC/SC hiện có; Developer mới dùng Oracle SDK socket thật. Đây vẫn là Oracle Simulator, không phải ký ở host.
- Giao diện Developer có trang thẻ/PIN/hồ sơ; chưa bổ sung chữ ký phát hành của Developer vào state machine gửi duyệt. Approval vẫn do Approver ký độc lập.


## Cổng Oracle tuần tự từ19001 — thay chính sách cổng trống ngẫu nhiên

- Cấp theo mốc tăng dần19001..65535, dùng `port_policy=sequential-19001-v1` trên slot và catalog; persist `last_simulator_port` trước khi chạy VM. Mốc không giảm, kể cả một cổng từng bị bỏ qua do bận. Hết dải trả409 SIMULATOR_PORT_RANGE_EXHAUSTED, không quay vòng sang cổng đã dùng.
- Lưu cổng cho từng slot. Khi bridge khởi động, chuyển các slot legacy sang dải này mà không sửa NVM, khóa, Card ID/PIN. Thẻ gốc PC/SC tiếp tục9025; chỉ các slot SDK do RuntimePool quản lý dùng dải mới.
- Trong một bridge, khóa catalog dùng chung bảo đảm các yêu cầu tạo thẻ đồng thời không cấp trùng. Trước cấp/start, thử bind cổng trên localhost (exclusive trên Windows). Nếu cổng đã lưu bị process khác chiếm lúc khởi động, cấp số cao hơn và lưu lại; không kết nối vào process lạ, không đổi danh tính thẻ.
- Không thể giữ một socket đặt chỗ xuyên suốt việc giao cổng cho jcsw.exe; nếu process khác chiếm đúng khoảng chuyển giao thì Oracle từ chối bind, thao tác báo lỗi an toàn. Lần thử lại kiểm tra cổng và cấp số mới nếu cần. Không hứa cổng không bao giờ thay đổi khi có xung đột bên ngoài.


## CAP mới: K ngẫu nhiên và KEK dẫn xuất từ PIN

- Thẻ cấp mới ưu tiên build/card-envelope. K AES và khóa CMAC bản ghi sinh ngẫu nhiên, bọc bằng KEK PBKDF2/PIN + salt + bí mật thẻ, có tag xác thực; đổi PIN chỉ đổi envelope. Cặp ECDSA lưu trên thẻ, public key đăng ký DB; K/KEK rõ nằm trong transient, xóa khi hết phiên. Chi tiết ở D:/JavaCard/docs/CARD_KEY_ENVELOPE.md.
- Giữ recovery có authorization ký, nonce/generation, commit nguyên tử PIN/envelope. 25 test jCardSim,19 native/integration và4 ngắt nguồn đạt; bộ16 CardSlots cũng đạt. Không thay web/API backend; cập nhật bridge chấp nhận capabilities13 byte và báo data_key_model.
- Phạm vi triển khai: thẻ mới. Thẻ đã cấp giữ CAP/NVM cũ, không cài đè hay tự cấp lại khóa. Chuyển đổi thẻ cũ còn cần quy trình riêng; không coi thao tác restart là migration.


## 21/12 — PIN lần đầu và thông báo

Backend: tài khoản mới qua Admin có cờ `card_activation_required`; tài khoản hiện hữu giữ nguyên. Chưa cấp thẻ thì chờ cấp thẻ; sau cấp thẻ PIN ban đầu cố định 111111 được áp dụng tại bridge cục bộ. API nghiệp vụ bị chặn trong giai đoạn này. Chỉ bằng chứng PIN-state có chữ ký hợp lệ và generation tăng mới bỏ cờ; không có API cho frontend tự xác nhận. PIN không lưu PostgreSQL hay log.

Web: màn hình thiết lập PIN riêng thay toàn bộ workspace tới khi backend xác nhận. Kết nối đúng ảnh thẻ theo chủ tài khoản; PIN nhập trong frame cục bộ. Chuông thông báo riêng từng người, 10 mục/trang, đánh dấu đã đọc có kiểm tra chủ sở hữu. Thông báo tạo tài khoản/cấp thẻ/hoàn tất kích hoạt cho chủ thẻ và Admin; nội dung mã hóa AES-GCM trong DB. Endpoint đọc thông báo có tính idempotent theo read_at (retry giữ nguyên).

Thẻ cũ approver/tutu chưa hỗ trợ recovery và chủ thẻ đã quên PIN: giữ nguyên NVM; chưa thu hồi/thay thế. Không thể hứa chuyển dữ liệu chưa đồng bộ từ thẻ nếu không có PIN hoặc đường recovery được cấp trước.


### Chốt giữ thẻ cũ

Người dùng chọn giữ nguyên thẻ cũ và chỉ áp dụng mô hình PIN+salt bọc K cho thẻ mới. Hủy kế hoạch thay thế approver/tutu trong đợt này; không chạy công cụ replacement. Hai thẻ ACTIVE và hồ sơ cũ không đổi. Tài khoản mới tạo qua Admin phải đổi PIN ban đầu 111111 trước khi vào nghiệp vụ; không áp chính sách đó hồi tố lên tài khoản cũ.

Kiểm tra đã đạt: luồng Oracle kích hoạt/PIN sai/PIN trùng/restart; khôi phục PIN trên CAP mới giữ dữ liệu; thông báo riêng tư và phân trang; web 172 test, lint/typecheck/build; backend lint/mypy. Các bài kiểm tra native dùng NVM và schema DB riêng.


## Khôi phục PIN do chủ thẻ hoàn tất — 21/12/2026

**Backend/applet:** thẻ mới dùng CAP owner-recovery (key model4, recovery mode2). S riêng từng thẻ mã hóa ở backend, RSA-OAEP-SHA256 vận chuyển tới thẻ với public key có chứng thực ECDSA; HKDF tạo R bọc K. KEK vẫn chỉ PIN+salt/PBKDF2, giữ K và ciphertext khi reset. Cập nhật nguyên tử PIN/envelope/counter và hai pha S hiện tại/đang chuyển. Một yêu cầu mở/thẻ, Admin không tự duyệt và không thực thi bước đặt PIN mới; chủ thẻ là người thực hiện. Giữ API legacy tách biệt và chặn Admin reset trực tiếp trên thẻ custody mới. Thẻ cũ không thay đổi CAP/NVM/khóa/PIN.

**Web:** Thẻ của tôi → PIN & bảo mật → Quên PIN / Mở khóa thẻ. Admin vào Quản lý thẻ → Khôi phục PIN chỉ có Duyệt/Từ chối/Gia hạn. PIN mới nhập hai lần trong frame cục bộ của chủ thẻ; không có PIN tạm. Thông báo dẫn tới đúng mục; danh sách 10 mục/trang. Nhãn hiệu lực thẻ tách trạng thái kết nối Oracle.

Chi tiết, API và hướng dẫn: [OWNER_PIN_RECOVERY.md](OWNER_PIN_RECOVERY.md).

## Khóa persistence không phụ thuộc Windows

Theo yêu cầu bỏ DPAPI ở backend: `AUDIT_KEY_FILE` nay chứa khóa 32 byte biểu diễn 64 ký tự hex, cùng định dạng khóa mà `AUDIT_KEY` đã hỗ trợ. Cấp qua secret mount/file quyền riêng hoặc biến môi trường; không đặt trong DB/Git. File không tự được mã hóa; giới hạn đọc cho tài khoản dịch vụ là trách nhiệm triển khai. POSIX từ chối quyền group/other. Lỗi hoặc thiếu khóa không sinh khóa thay thế và không fallback sang khóa dev.

Chuyển bản cũ dùng công cụ một lần trên Windows để giữ đúng khóa hiện tại, kiểm tra AES-GCM trước khi đổi `.env`. Backend không còn import/gọi DPAPI. Các công cụ giữ khóa backup/DB cũ ngoài backend vẫn riêng, chưa chuyển toàn hệ thống sang hệ điều hành khác. Backup mã hóa đồng bộ gồm cả file khóa đang cấu hình. Chi tiết: [PERSISTENCE_KEY.md](PERSISTENCE_KEY.md).

## Một nơi quản lý vai trò dự án trên web

Theo yêu cầu người dùng, Admin chỉ gán/gỡ membership tại **Dự án & thành viên → dự án → Thành viên**. Mục Người dùng không còn menu Phân quyền dự án, nút Gán vào dự án hoặc thao tác gỡ quyền. Tạo tài khoản chỉ tạo thông tin đăng nhập; sau thành công có thể mở chi tiết chỉ xem dự án/vai trò đã cấp. URL chi tiết cũ có `?assign=1` cũng chỉ hiển thị danh sách chỉ đọc, không còn form phân quyền. Đặt lại mật khẩu/vô hiệu hóa/kích hoạt/xóa vẫn ở menu ⋯ danh sách Người dùng. API, quyền backend và membership hiện có không thay đổi.

Tên mục cuối cùng được rút gọn thành **Dự án**. Giữ hai trang tách biệt: danh sách → bấm tên dự án → chi tiết có các tab. Tạo dự án và gán vai trò dùng modal, gỡ nằm trên từng dòng thành viên và có xác nhận. Không dùng bố cục danh sách dự án bên trái/thành viên bên phải. Các đường dẫn `/admin/projects` và `/admin/projects/:id?tab=members` cùng quyền hiện tại được giữ nguyên.


### 2026-12-22 — Chuyển thẻ qua tự cấp của chủ thẻ

Bỏ công cụ Admin sinh/đặt PIN và chuyển hạn mức. Công cụ chuyển thẻ chỉ đọc sau
PIN do chủ thẻ nhập hoặc luồng khôi phục chủ thẻ đã được Admin duyệt; lưu hồ sơ,
ảnh và biên nhận đã đối soát trước khi thu hồi. Journal AES-GCM không chứa PIN,
token hay hash body PIN; journal cũ chứa PIN không được tự phát lại.

POST `/cards/{card_id}/replacement` là thao tác Admin có Idempotency-Key,
expected_version và expected_sign_counter. Khóa User trước Card, kiểm tra thành
viên chủ thẻ và chặn khi có STARTED/UNKNOWN; thu hồi nguồn và mở lại self-enrollment
trong cùng giao dịch. Giữ chỉ một Card ACTIVE. Không xóa nguồn, khóa cũ hay lịch
sử; Card ID/ECDSA mới không kế thừa các lượt duyệt cũ.

Chủ thẻ tiếp tục self-enrollment hiện có. Slot mới xác định theo chủ và Card ID
nguồn vừa thu hồi để retry không tạo thêm cổng/NVM. Cho cùng chủ mở lại phiếu cấp
đã hoàn tất trong 15 phút nếu thẻ đó còn ACTIVE, nhằm đối soát mất phản hồi/ảnh;
phiếu Admin vẫn ràng buộc phiên, các signing challenge không thay đổi ràng buộc
phiên. Bản xuất bền là bắt buộc vì không có hai thẻ hoạt động song song.

Không có PIN và cũng chưa provision recovery thì dừng, không vượt mã hóa để lấy
dữ liệu. Chi tiết và lệnh vận hành: `docs/CARD_REPLACEMENT.md`.

## 2026-12-22 — Tổng quan Admin theo bố cục đã duyệt

- Bốn số liệu đặt đầu trang, dùng duy nhất `GET /admin/overview`; hiển thị đúng số 0, không dùng số minh họa. Làm mới mỗi 30 giây khi trang đang hiển thị; ngừng polling khi phiên bị từ chối.
- Việc cần xử lý chỉ hiện nhóm có dữ liệu, nhãn ngắn và số lượng cạnh tên. Phân vai trò mở Dự án; khôi phục PIN mở đúng Card ID/tab recovery. Nhiều yêu cầu/dự án vẫn có liên kết riêng. Triển khai đang chạy không đồng thời hiển thị trạng thái không có việc.
- Hai khối Thẻ cấp gần đây / Hoạt động gần đây cân chiều cao trên desktop, xếp dọc trên mobile. Dùng tối đa 5 mục; hồ sơ và ảnh lấy từ API có xác thực, không dựng người dùng hoặc thẻ giả.
- Giữ tên trường `self_issued` để tương thích client cũ, nhưng nội dung nay gồm mọi enrollment đã hoàn tất trong 14 ngày trên thẻ còn ACTIVE (cả tự cấp và Admin cấp). Không coi danh sách này là hàng đợi duyệt hồ sơ.
- Lọc đăng nhập/đăng xuất thành công và các sự kiện kỹ thuật thường lệ ngay tại truy vấn Tổng quan, trước khi lấy 5 mục. Giữ sự kiện thất bại/bảo mật và toàn bộ dữ liệu Audit gốc; không xóa lịch sử.

## 2026-12-22 — PIN hiển thị sáu ô, tối đa sáu chữ số

- Mọi trường PIN của frame Oracle và console cục bộ dùng chung bộ nhập 6 ô; chỉ nhận 0–9, tối đa 6 ký tự khi gõ/dán/điền tự động; chỉ gửi khi đủ đúng 6 số và người dùng bấm xác nhận.
- Một input native có nhãn giúp bàn phím, paste, Backspace/Delete, chọn vùng và trình đọc màn hình hoạt động thống nhất; sáu ô bên ngoài là lớp hiển thị. PIN che mặc định, nút hiện/ẩn của bước ký giữ nguyên. Không thêm ô OTP/tokens vào React hoặc gửi PIN qua postMessage.
- Các thao tác xóa `.value`, reset form, pagehide hoặc kết quả/lỗi đều xóa đồng bộ số hiển thị; không giữ PIN trong thuộc tính DOM, URL, storage hoặc log. Không thay ô mật khẩu tài khoản, logic mã hóa, giới hạn thử PIN, quyền hoặc APDU.
- Giới hạn UI này áp dụng cả ô PIN hiện tại theo yêu cầu mới; khả năng đọc PIN legacy dài hơn ở tầng giao thức không bị sửa trong task giao diện.
- Tài nguyên chung ở `tools/oracle_bridge/pin_assets/`, phục vụ theo whitelist trên `/frame-assets` và `/card-console`; giữ các chính sách CSP/no-store hiện có.

## 2026-12-22 — Điều tra sự cố bằng ba agent, qua 9Router

- Thêm `diagnostics.read/create` vào ma trận quyền tập trung. Developer mở điều tra cho yêu cầu của mình; Approver trong dự án; Admin thuần chỉ đọc. Quyền gốc được kiểm lại khi chạy công cụ/nhận bằng chứng/chốt báo cáo. Agent không có SQL, runner token, shell hoặc chức năng ký/cài.
- Case, agent runs, evidence, tool calls và collection tasks lưu bền ở 5 bảng mới (migration 0023); nội dung nhạy cảm mã hóa qua lớp AES-256-GCM hiện có. Một case active/deployment, worker có lease, hạn thời gian và ngân sách; phân tích lại tạo case mới, không sửa bằng chứng cũ.
- Gọi Responses API tương thích OpenAI qua `DIAGNOSTICS_BASE_URL` (9Router localhost 20128), model `cx/gpt-6.1-sol`. Khóa gateway chỉ ở backend/tệp cục bộ ngoài Git. Lỗi nhà cung cấp/đăng nhập hết hạn không được coi là phân tích thành công và không tự đổi model.
- API thật: POST/GET `/deployments/{id}/diagnostic-cases`; GET `/diagnostic-cases/{id}`, `/evidence`, `/evidence/{source}`; POST `/cancel`; GET `/report?version=N`. Lối `/report.pdf` giữ làm alias. `binary=true` trả bytes không có Content-Disposition để React chủ động lưu tệp, tránh attachment bị xử lý hai lần trong trình duyệt; mặc định API trả application/pdf với tên đính kèm. Cả hai lối có cùng kiểm tra quyền/phiên bản, no-store/nosniff.
- Collector chỉ dùng ADB đọc cố định và runner token đã bind. Log runtime yêu cầu đúng bản hiện tại, version/hash khớp, UID không chia sẻ; lọc theo cửa sổ thời gian, che bí mật trước khi gửi. Không có log hoặc Emulator offline phải hiển thị thiếu bằng chứng, không suy ra ứng dụng an toàn/lỗi từ việc thiếu log.
- PDF từ kết quả đã chốt, Times New Roman cỡ 13, nguồn tham chiếu nhỏ hơn, tiêu đề lớn hơn. Tên file DD-MM-YYYY_HH-MM-SS theo giờ Việt Nam lấy từ thời điểm agent chốt báo cáo trong DB (`case.updated_at`), không lấy thời điểm tải; tải lại giữ timestamp. Không xuất log thô, không gắn chữ ký ECDSA giả.
- Không tạo tab chat/menu AI mới. Developer vào từ yêu cầu hoặc chi tiết triển khai; Approver từ triển khai. Rollback tiếp tục là yêu cầu nghiệp vụ riêng, đúng người tạo/người ký, không có nút tự rollback của AI.
- Triển khai chỉ bản đầu theo `DIAGNOSTICS_RUNBOOK.md`; nguồn/mapping/retrace, phản hồi và thu thêm log chưa triển khai. Không đổi applet, NVM, PIN, tài khoản hoặc mã Android trong task này.

## 22–23/12/2026 — Developer card confirmation before submission

- Every new submit/resubmit needs a session-bound Developer card signature. Dedicated SUBMISSION operation, five-minute maximum TTL, current descriptor/revision/card/key/PIN-generation checks, one-use consumption and a unique persisted evidence row per request/revision. Ordinary AUTH or Approver proofs cannot substitute.
- Existing PIN-gated AUTH_PROOF APDU signs a backend ticket whose nonce binds a domain-separated canonical submission digest. No CAP/NVM/key/record migration. Historical requests remain intact; future submissions cannot use a legacy unsigned path.
- Signature verification, encrypted evidence and PENDING_APPROVAL transition commit atomically. Developer evidence never counts toward Approver quorum or deployment authorization.
- Web creates a draft first, then opens the dedicated local PIN frame. React does not receive PIN/proof; success is reconciled with the exact operation ID returned by backend. Resubmission retains its original request snapshot until result reconciliation.
- API change and Android client compatibility are documented in DEVELOPER_SUBMISSION.md. Migration 0024 is additive; encrypted pre-migration database backup was verified before applying it. All pre-existing table counts were unchanged.
