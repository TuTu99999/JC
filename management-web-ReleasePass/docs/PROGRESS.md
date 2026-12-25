# Tiến độ ReleasePass

## 2026-12-22 — Đề xuất multi-agent điều tra sự cố triển khai

- Viết `docs/MULTI_AGENT_DEPLOYMENT_INVESTIGATION.md`: kiến trúc collector + backend tool gateway + hai agent điều tra và một agent tổng hợp; luồng, quyền ba vai trò, API/bảng đề xuất, bằng chứng mã hóa, giới hạn, UI, test và kịch bản demo.
- Làm rõ backend đọc DB có kiểm quyền; agent không có SQL hoặc credentials DB/runner/thẻ. Agent chỉ phân tích, rollback đi theo yêu cầu và chữ ký mới của Approver. Không đổi deployment status theo AI.
- Chỉ bổ sung tài liệu thiết kế; chưa triển khai API, bảng, worker, collector hoặc gọi provider AI; không thay code/chạy migration hoặc sửa thẻ/NVM. Đã đối chiếu các điểm tích hợp với mã runner/backend/web hiện có.

## 2026-12-22 — Chi tiết quản lý thẻ thành trang riêng

### Web
- Theo yêu cầu chốt: Admin chỉ xem Hồ sơ chủ thẻ, không có nút/form sửa. Chủ thẻ sửa tại Thẻ của tôi → Hồ sơ → Sửa hồ sơ, tiếp tục rồi xác nhận PIN trong bridge để lưu. Mã nhân viên và Card ID không tự sửa. Cập nhật đang chờ tự hiện trong Hồ sơ để tiếp tục; chưa xác nhận không thay dữ liệu hiện tại. Giữ validation tại ô nhập, retry cùng ý định và đối soát trạng thái backend.
- Bảng Quản lý thẻ căn giữa tiêu đề/nội dung các cột. PIN & bảo mật có ô Đổi PIN ngang rộng ở trên, Quên PIN / Mở khóa thẻ cạnh nhau bên dưới; Đổi PIN mở trang riêng `/my-card/change-pin`, form căn giữa và vẫn giữ kết nối.
- Chuyển drawer bên phải sang `/admin/cards/:cardId`, giữ sáu tab và các luồng hồ sơ, chính sách, hỗ trợ PIN, thu hồi, lịch sử. Giao diện có tiêu đề chủ thẻ, mã thẻ, trạng thái và vùng nội dung rộng; responsive 1440px/390px. Liên kết cũ được chuyển tiếp; F5 giữ tab, quay lại giữ bộ lọc danh sách.
- Thêm cột mã thẻ để phân biệt các thẻ cùng chủ. Thẻ đã thu hồi hiển thị ngừng sử dụng, ngày hiệu lực cũ chỉ để tham khảo; khóa sửa chính sách và ẩn nút thu hồi lần nữa.
- Kiểm tra đạt: lint, TypeScript, build; 23 unit/component và 24 E2E liên quan, thêm một E2E kiểm chính sách sau thu hồi. Kiểm browser với backend thật: sáu tab, F5, liên kết quay lại, hai kích thước màn hình và không lỗi JavaScript; không thay dữ liệu thẻ.

### Backend / applet / bridge
- Cho phép chủ thẻ tạo cập nhật của chính mình qua API profile-changes có sẵn. Giữ tương thích yêu cầu Admin cũ; hoàn tất vẫn bắt buộc bằng chứng ký của đúng chủ thẻ, kiểm phiên bản/counter/thẻ active, không cho thay mã nhân viên. Không sửa applet/NVM hay dữ liệu thẻ demo. Chỉ đổi tiêu đề frame xác nhận hồ sơ thành trung tính với người tạo.
- Kiểm tra đợt chốt: lint/TypeScript/build, mypy 88 file, 41 unit web, 9 backend và 2 native Oracle đạt. Native kiểm cả yêu cầu Admin tương thích và chủ thẻ tự tạo, ghi/đọc lại hồ sơ thực, chặn payload chèn thêm và phát lại. Hai E2E tự sửa hồ sơ và 8 E2E PIN/kết nối đạt ở 1440px/390px; 9 ca giao diện chi tiết/validation liên quan đạt. Lần Oracle đầu không kết nối được socket lúc khởi tạo; chạy lại với thư mục tạm ngắn đạt, không đổi runtime hoặc dữ liệu để vượt kiểm tra.
- Đối chiếu chỉ đọc: thẻ `4f001006-2150-430e-bd59-5c0050b61f09` của approver đã thu hồi do REPLACED; thẻ `92c3686f-78f4-41d3-ae56-63d332091ee3` vẫn ACTIVE. Thu hồi theo Card ID, không đồng nghĩa vô hiệu hóa tài khoản hoặc thu hồi mọi thẻ của chủ đó.

## 2026-12-22 — Tách giao diện và nghiệp vụ Quên PIN / Mở khóa thẻ

### Backend / applet / bridge
- Thêm purpose cho yêu cầu hỗ trợ, capability có bằng chứng ký khi cấp thẻ, migration 0022 và giao thức mở khóa lượt thử riêng. Chủ thẻ thực hiện sau khi Admin duyệt; không có PIN trong API mở khóa, Admin không đặt PIN thay chủ thẻ.
- Applet mới lưu journal + counter mở khóa trong NVM, kiểm tra vé/nonce/chữ ký và bảo vệ đối soát sau mất điện. Không đổi PIN, K/KEK, hồ sơ/ảnh, khóa ECDSA, hạn PIN hay lịch sử phê duyệt.
- Native Oracle: 3 ca mở khóa đạt, gồm nhập sai 3 lần → duyệt → mở khóa → dùng lại PIN cũ, restart và 2 điểm ngắt điện. Phát lại vé cũ sau khi khóa lại không khôi phục lượt thử. 2 ca quên PIN trên CAP mới đạt, giữ hồ sơ/ảnh sau reset/restart. Mọi native test dùng schema/NVM tách riêng.
- Giữ nguyên CAP/NVM thẻ đã cấp; thẻ cũ chưa có lệnh mới báo không hỗ trợ. Thẻ tạo mới dùng CAP đã build riêng tại `build/card-unlock`.
- Backup đầy đủ đã kiểm thử phục hồi: `rpstack-20261222T115039-9dac41a8.rpsys`, D/E, AES-256-GCM, 1.237 file đối soát, gồm NVM cũ.

### Web / giao diện
- Hai thẻ lựa chọn khác màu/icon, hai trang riêng có 3 bước; form đặt PIN mới chỉ có ở Quên PIN. Mở khóa chỉ xác nhận khôi phục 3 lượt và giữ PIN cũ. Admin có hai tab duyệt riêng, thông báo và liên kết Tổng quan mở đúng mục đích.
- Giữ bộ nhập PIN 6 ô, không đưa PIN vào React/postMessage. Hai luồng có trạng thái chờ/duyệt/từ chối/hết hạn/hoàn tất, phân trang 10 và chặn yêu cầu trùng giữa hai luồng.
- OpenAPI xuất từ backend, type web đã sinh lại; mock phân biệt purpose và không thay ngày PIN/approval khi mở khóa. Kiểm thử UI desktop/mobile cho cả hai luồng, bao gồm owner request → Admin duyệt → chủ thẻ thực hiện.
- Log kiểm tra: `.runtime/pin-flows-*`, `.runtime/pin-unlock-native.log`, `.runtime/pin-unlock-powercut.log`; ảnh hai trang ở `.runtime/pin-forgot-1440.png`, `pin-unlock-1440.png`, bản mobile tương ứng 390px.
- Kết quả chốt: ruff, mypy 87 file, ESLint, TypeScript và build đạt; **325 backend passed / 33 skipped**, **190 unit web**, **114 E2E web** đạt. Native chạy riêng **3 mở khóa + 2 quên PIN** đạt, gồm restart/mất điện và chống mở lại bằng vé đã hoàn tất. 14 APDU monitor tests và 8 flow frame × 2 kích thước đạt. Lần unit đầu có một timeout khi chạy đồng thời nhiều bộ; chạy lại đủ 190 ca với 2 worker đạt, không sửa hành vi để bỏ qua kiểm thử.
- Đã áp dụng migration **0022**, nạp lại backend/bridge và kiểm tra health web 5173 / backend 8001 / bridge 8766. Đối chiếu số bản ghi với backup không thay đổi (18 users, 17 cards, 50 approvals, 55 requests, 39 deployments, 22 receipts, 1 custody, 0 yêu cầu hỗ trợ); không cấp lại hoặc đặt PIN thẻ cũ. Script đối soát chỉ đọc `.runtime/check-pin-flows-deployed.py`.

## 2026-12-15 — F5 giữ kết nối thẻ, kết thúc phiên nhả đầu đọc rõ ràng

- Nguyên nhân: iframe session gọi POST /card-console/release trong pagehide; F5 vì vậy bị xử lý như đăng xuất. Parent cũng gửi release trong cleanup khi component unmount. Bỏ cả hai hành vi ngắt ngầm; pagehide chỉ dừng timer/xóa token trong iframe đã rời trang. Frame mới đọc connection/status của chính phiên đã được khôi phục qua cookie, không tự giả kết nối hoặc tự gọi connect/nhập PIN.
- AuthProvider kết thúc đăng nhập qua handshake release rõ ràng: dừng dùng token, hủy truy vấn, đợi frame gửi release/ack (tối đa 2 giây) rồi mới xóa cache và gỡ workspace. Ngắt kết nối thủ công vẫn dùng endpoint cũ; nguồn postMessage/origin/flow/operation_id vẫn phải khớp. Không lưu token/PIN/trạng thái giả vào localStorage/sessionStorage, không kéo dài hạn đăng nhập.
- Đối chiếu cấu hình hiện tại: phiên web 28.800 giây (8 giờ); xác thực PIN khoảng 300 giây (5 phút), hết PIN authorization không đồng nghĩa ngắt kết nối vật lý.
- Kiểm thử: lint/typecheck/build đạt, toàn bộ 130 unit/component pass (gồm đợi nhả thẻ khi logout/hết hạn), 16 E2E auth/F5/trang/kết nối/account pass. Opt-in Oracle NVM tạm + schema DB test riêng: 4/4 pass, gồm browser reload giữ kết nối, frame mới đọc lại đúng owner, đổi PIN test, sai Card ID bị chặn, ngắt thủ công và release khi logout. Không dùng PIN hoặc ảnh NVM demo của người dùng.
- Mã kiểm browser Oracle: tools/test_connection_lifecycle.cjs; luồng reload dùng page.reload thực, không ghi fake trạng thái thẻ ở browser. Trang đang mở trước khi sửa cần tải lại và kết nối một lần để nạp handler mới; những lần F5 tiếp theo giữ kết nối trong phiên còn hiệu lực.

## 2026-12-15 — Áp dụng Tổng quan theo ảnh cuối, nút đúng vai trò

- Web: RequestOverview là một card thông tin, bỏ card APK/trạng thái, Revision/hash/bảng Lượt duyệt dư. Nút hành động nằm cuối card, căn phải; giữ các component nghiệp vụ và permission helper hiện có ở dạng compact. Trang ký vẫn giữ tiến độ nhóm và quy trình review/PIN; dialog sửa/reject/revoke và thao tác Admin đối soát không bị bỏ. Không đổi backend hoặc hợp đồng API.
- Dữ liệu: tên môi trường/thiết bị khớp đúng ID trong request; người tạo dùng requester_id, người duyệt dùng approver_id/approver_ids và tên thành viên trả từ backend; thời gian đúng epoch theo giờ Việt Nam. Mã rút gọn chỉ để xem, nút copy đủ ID. API lỗi/thiếu bản ghi không giả tên hoặc trạng thái thành công.
- Đã kiểm web thật bằng Admin/Developer/Approver, đối chiếu mọi trường với response backend, copy ID và kiểm nút theo role; desktop/mobile không tràn ngang. Không nhập PIN hay tạo dữ liệu thật. Báo cáo `.runtime/request-overview-live-report.json`, ảnh `.runtime/request-overview-live.png` / `.runtime/request-overview-mobile-live.png`.
- Kiểm thử web lint/typecheck/build và toàn bộ 128 unit/component đạt. E2E toàn bộ 87 bài: lượt đầu 84 pass, 3 fail do test vẫn tìm khối cũ (0/2 trên Tổng quan, Chi tiết kỹ thuật) và đợi sidebar đang đóng trên mobile. Cập nhật đúng vị trí kiểm dữ liệu/API, chạy lại trọn 3 file liên quan 14/14 pass, gồm đủ 3 bài lỗi; không còn lỗi chưa xử lý. Năm ca mới đối chiếu thông tin, copy mã và nút từng tài khoản/desktop/mobile. Kiểm revision dựa response API thay vì chữ Revision đã bỏ trên UI.
- Đổi PIN: card ở giữa, rộng tối đa 576px; iframe form tối đa 420px, xếp PIN hiện tại/PIN mới/nhập lại từ trên xuống, nút dưới cùng rộng bằng ô nhập. Đổi nhãn rõ PIN mới; không thay xác thực, chính sách hay thao tác thẻ. Bỏ dòng 10–1024 ký tự ở Đổi mật khẩu, giữ minLength/maxLength và kiểm phía backend. Test `tools/test_change_pin_layout.cjs` dùng CSS/JS frame thật, chặn mọi API thẻ bằng dữ liệu giả: đạt ở 1440/390px, nhập lại sai bị chặn, dữ liệu nhập được xóa sau lỗi/thành công, không mở kết nối mới; native iframe test 1 pass và reader-auto 5 pass.
- Quyền Android: đọc trực tiếp AndroidManifest của hai file 1.0-ui (`4a95eccb…e72b2644`) và 2.0 (`b781c755…8cefa89d`) đang so sánh: cả hai không khai báo permissions. Backend so sánh cũng trả permissions_added=[] và permissions_removed=[], nên dấu gạch hiện tại đúng với dữ liệu. comparison_version là mã chống dùng bản so sánh cũ, không phải quyền Android. Chưa sửa file APK hoặc dữ liệu quyền trong DB.
- So sánh APK: mới tạo ảnh mockup theo yêu cầu, chưa áp dụng ảnh này vào code.

## 2026-12-15 — Dọn triển khai Operator cũ và tập trung nhật ký yêu cầu

- Dữ liệu: lưu trữ đúng 31 lượt terminal do tài khoản `operator` đã vô hiệu hóa chuẩn bị (29 thành công, 2 hủy). Sao lưu toàn DB trước thay đổi vào `D:\JavaCard\backups\precleanup\operator-deployments-20261215T132401Z.rpsys`, mã hóa bằng khóa backup Windows hiện có; giải mã trong RAM, đối chiếu SHA-256 và kiểm tra danh mục pg_restore trước khi cập nhật.
- Backend: migration 0018 thêm deployments.archived_at; các danh sách project/device, lịch sử và CSV loại lượt đã lưu trữ. Giữ bản ghi gốc, current_deployment_id, base/target của yêu cầu, bằng chứng và approval CONSUMED để so sánh/rollback vẫn đúng. Đối chiếu nội dung users/cards/card_keys/artifacts/release_requests/approvals/quota_transactions không thay đổi; ghi audit thao tác theo yêu cầu người dùng. Báo cáo `.runtime/operator-deployment-cleanup-report.json`.
- Web: bỏ Hoạt động mới nhất khỏi Tổng quan, So sánh APK, Bằng chứng; chỉ Nhật ký yêu cầu hiển thị diễn biến. Bỏ khối JSON Chi tiết kỹ thuật khỏi kiểm chứng và gallery. Yêu cầu PENDING_APPROVAL được API xác nhận chưa có approval ở revision hiện tại hiển thị Chờ ký duyệt cho các điều kiện phụ thuộc chữ ký; kiểm APK/khóa phát hành vẫn thể hiện kết quả thật. Lý do kiểm chứng thông dụng được dịch tiếng Việt; không thay cơ chế xác minh hoặc quyền triển khai.
- Đối chiếu yêu cầu trong ảnh `d6f5fdc0-f049-4a54-a01e-374c93e1f9b4`: trạng thái PENDING_APPROVAL, 0 approval, đúng là chưa ký. Web thật xác nhận danh sách triển khai mới trống, bộ lọc của Approver hoạt động, lịch sử không còn deployment test và nhật ký yêu cầu vẫn còn. Báo cáo `.runtime/deployment-cleanup-live-report.json`, ảnh `.runtime/verification-pending-live.png`.
- Kiểm thử: backend ruff/mypy đạt, 310 pass/18 skip (gồm test lưu trữ giữ nguyên baseline và lượt đã tiêu thụ); web lint/typecheck/build và 128 unit/component đạt. 9/9 E2E ký/triển khai và bố cục ba kích thước đạt. Không thêm tài khoản hoặc đổi PIN/NVM. Tab Triển khai vẫn được giữ trong lúc người dùng cân nhắc bố cục; chưa áp dụng đề xuất thiết kế lại Tổng quan.

## 2026-12-15 — Gom lịch sử Approver, bố cục Tài khoản mới

- Backend: thêm GET /me/activity và CSV, SQL hợp nhất sự kiện ký/hủy, các mốc triển khai/rollback, giao dịch hạn mức; lọc quyền theo Approver project và quota owner, lọc ngày/loại/project, phân trang trước khi tải detail. Không đổi schema DB hay ghi lại sự kiện cũ. CSV xuất hết kết quả lọc, chống công thức. Đã xuất OpenAPI và sinh lại web types; các test riêng SQL/history 3 pass.
- Web: một menu /history, bỏ lịch sử Hạn mức ký, giữ Biên nhận thẻ + Nhật ký yêu cầu. Tải CSV bên phải dòng thời gian, bỏ subtitle tên dự án dưới tiêu đề lịch sử. UI Tài khoản áp dụng ảnh đã duyệt, danh sách dự án phân trang 10 mục. Biên nhận chưa đọc không còn —/32; bỏ hai text PIN/ECDSA dư trong overview thẻ. Mock dùng đúng kiểu/quyền lịch sử mới, không giả dịch vụ production.
- Kiểm chứng backend: ruff/mypy đạt; 309 test pass, 18 skip theo điều kiện môi trường, gồm 3 test history mới kiểm quyền/phân trang/CSV. Web: lint/typecheck/build đạt, 127 unit/component pass. E2E toàn bộ 82 bài: lượt đầu 79 pass, 3 fail; sau cập nhật các locator theo giao diện mới và chạy lại khi code ổn định, chạy lại cả hai file liên quan 21/21 pass (gồm đủ 3 bài lỗi). Không còn bài lỗi chưa xử lý.
- Web thật: kiểm tài khoản desktop/mobile, lịch sử thực 150 sự kiện, lọc 6 giao dịch hạn mức và tải CSV cùng bộ lọc; F5 giữ đăng nhập/ngày/loại đã chọn. Báo cáo `.runtime/history-account-live-report.json`; không tạo tài khoản mới hoặc thay đổi PIN/thẻ thật. Cache lịch sử được làm mới sau ký/hủy duyệt, nhận khoản cấp và thay đổi trạng thái triển khai.

## 2026-12-15 — Rút gọn form cá nhân, phản hồi kiểm tra biên nhận và nút mắt

- Các PersonalCardFrame (đọc thẻ/biên nhận/hạn mức, nhận hạn mức, đổi PIN) dùng presentation compact: bỏ nút Ẩn bảng thao tác, header Oracle, khối Card ID/chủ thẻ, APDU và trạng thái kết nối lặp. Giữ ô PIN/nút nghiệp vụ/thông báo kết quả hoặc lỗi; dùng kết nối hiện có, không mở đầu đọc mới. Iframe cá nhân bỏ viền khung lớn và giảm chiều cao tối thiểu. Form cấp thẻ Admin không bị mất chọn ảnh/định danh cần đối chiếu.
- Nút Kiểm tra biên nhận đã lưu hiện Đang kiểm tra, khóa gửi lặp và báo số biên nhận thực backend trả về kèm thời điểm; số 0 báo rõ chưa có biên nhận. Nút chỉ tải lại archive trên server, không giả rằng đã đọc/lưu các biên nhận trong thẻ khi chưa xác thực PIN.
- Web thật: tài khoản approver bấm kiểm tra nhận 15 biên nhận, form lưu trữ chỉ hiện PIN/thao tác, không còn khối kỹ thuật trong ảnh người dùng. Hồ sơ vẫn xem được ở tab Hồ sơ. Báo cáo `.runtime/receipt-compact-live-report.json`, ảnh `.runtime/receipt-compact-live.png` (gitignore). Không nhập hoặc thay PIN trong lượt kiểm tra này.
- Đối chiếu Chức vụ của approver demo: GET /me/profile trả null và managed-profile trả chuỗi rỗng, dữ liệu chưa được khai báo; không tự gán chức vụ. UI hồ sơ hiển thị Chưa cập nhật cho trường rỗng thay dấu gạch; Admin bổ sung theo luồng hồ sơ có PIN chủ thẻ xác nhận.
- Đổi mật khẩu: thay chữ Hiện/Ẩn bằng Eye/EyeOff, giữ tên truy cập riêng cho từng trường, aria-pressed, tự che khi blur/sau 10 giây; không đổi hành vi gửi mật khẩu. Dialog tạo tài khoản đã dùng nút mắt sẵn.
- Kiểm chứng: lint/typecheck, 126 unit/component pass; 3 E2E biên nhận/đọc hạn mức/kết nối và 4 E2E tài khoản/đổi mật khẩu pass. Test frame thật bằng Node VM: 5/5 pass, kiểm form compact không mở kết nối mới và ẩn khối kỹ thuật. Đã thử ba nút mắt trên web thật, không gửi thay đổi mật khẩu; ảnh `.runtime/password-eye-live.png`.

## 2026-12-15 — Dọn tài khoản kiểm thử theo yêu cầu

- Đối chiếu các bộ sinh tài khoản `scripts/native_flow.py`, `tools/test_main_live.cjs`, `.runtime/live-new-card.cjs` và báo cáo tạo Approver riêng. Archive 9 tài khoản xác định do test tạo: `approver_test_b53ddd`, `demo_card_mxbvrse5`, `main_approver_b063e95f`, `main_approver_ef4f451c`, `main_developer_b063e95f`, `main_developer_ef4f451c`, `native_42c62a2001`, `native_59eb76a7dc`, `native_8a7ae305a7`.
- Dùng API archive chính thức: tài khoản biến mất khỏi danh sách thường, phiên bị thu hồi và thẻ ACTIVE liên quan chuyển REVOKED. Không xóa chứng cứ/lịch sử phát hành hoặc file NVM. Đối chiếu toàn bộ tài khoản/thẻ được bảo vệ trước/sau không đổi. Giữ nguyên admin, developer, approver, phamtu, pkt, tutu; operator/auditor cũ vốn đã tắt vẫn giữ trạng thái tắt, không bật lại.
- Kế hoạch trước thay đổi `.runtime/test-account-cleanup-plan.json`; kết quả đối chiếu `.runtime/test-account-cleanup-report.json`. Không chứa mật khẩu/PIN/token. Không sửa code nghiệp vụ hoặc tự tạo tài khoản/thẻ thay thế.

## 2026-12-15 — Đối chiếu một thẻ hoạt động cho mỗi Approver

- Đọc DB thực tế, không sửa dữ liệu/PIN: 10 tài khoản active có role Approver, 7 có đúng một thẻ ACTIVE, 3 không có thẻ ACTIVE (`native_59eb76a7dc`, `native_8a7ae305a7`, `pkt`). Không có owner giữ hai thẻ ACTIVE. Cả 7 thẻ đang hoạt động đều khớp đúng một ảnh Oracle theo Card ID + owner. Index PostgreSQL `uq_cards_active_owner` hiện diện và hợp lệ theo truy vấn metadata. Báo cáo `.runtime/approver-card-audit.json` không chứa PIN.
- Backend khóa dòng owner khi cấp và chặn thẻ ACTIVE hiện có; cả API thường và Oracle cùng dùng quy tắc đó. Bổ sung test gọi cả hai API với owner đã có thẻ (409), insert trực tiếp bị unique index chặn; thẻ REVOKED vẫn được lưu lịch sử. `pytest tests/test_own_cards.py`: 2 pass; Ruff pass.
- Applet có một OwnerPIN cho mỗi thẻ; đổi PIN gọi OwnerPIN.update trong transaction đồng bộ mã hóa lại dữ liệu. Fingerprint PIN trước chỉ phục vụ chặn tái sử dụng, không phải PIN thứ hai có thể xác thực. Không đọc/thử PIN các thẻ thật để thống kê và không yêu cầu PIN của các thẻ khác nhau phải khác dãy số.

## 2026-12-15 — Gỡ khung kết nối lặp, sửa sai chủ thẻ demo

- Web: nút Kết nối ở Thẻ của tôi thực hiện luôn, không mở thêm bảng có nút Kết nối/Ngắt kết nối. Khung điều khiển ẩn tự đóng khi có kết quả; hiển thị lỗi tại nút chính. Gỡ các nút kết nối chung khỏi mọi frame nghiệp vụ và nút kết nối PIN trùng trong console cũ; giữ một khu vực kết nối chung.
- Bridge: thêm kết nối theo thẻ riêng, kiểm registry ACTIVE/chủ thẻ, tra ảnh theo Card ID + owner, chọn ảnh và đọc lại danh tính thật. Phiên khác giữ đầu đọc bị chặn. Lập chỉ mục danh tính công khai 14 ảnh cũ, chọn lại original của approver demo. Không đổi PIN, khóa hoặc hồ sơ trên thẻ.
- Web thật: `.runtime/demo-connect-pin-report.json` xác minh một click phía trên, không còn khung lặp, form PIN mở đúng tài khoản demo, kết nối giữ khi đổi trang và ngắt bằng nút chính. `.runtime/owned-card-main-report.json` xác minh hai tài khoản dùng hai NVM riêng, READER_BUSY không chiếm phiên kia, quay lại demo chọn đúng original. Ảnh `.runtime/demo-card-single-connect.png`, `.runtime/demo-card-pin-owner-fixed.png` (gitignore).
- Kiểm tra: web lint/typecheck/build, 123 unit/component pass; 80 kịch bản E2E đã được kiểm tra qua lượt toàn bộ 72 pass và các lượt chạy lại 8 case sau cập nhật helper chờ trang thẻ/di chuyển nút archive mock ra ngoài phần chọn ảnh. Bridge 20 test pass, 4 test tự nhận reader pass, Ruff/mypy pass. Oracle tách biệt: 3 test vòng đời kết nối pass, API khôi phục thẻ khóa pass với đúng CAP recovery, browser khôi phục PIN pass sau bổ sung bước Admin ngắt kết nối chung để bàn giao. Không nhập/đổi PIN của thẻ demo trong kiểm tra web thật.

## 2026-12-15 — Khôi phục đăng nhập khi F5, bỏ chọn đầu đọc

- Backend: bổ sung POST /auth/session, cookie HttpOnly/Strict, Origin/header bảo vệ, khôi phục cùng token/hạn và kiểm tra lại tài khoản/thu hồi/hết hạn. Native login không đặt cookie. Logout thu hồi phiên và xóa cookie. Đã xuất lại OpenAPI.
- Web: chờ khôi phục trước điều hướng, giữ pathname/query/hash; lỗi mạng có Thử lại ngay trên URL cũ. Không đưa token vào localStorage/sessionStorage. Mock có broker cookie riêng chỉ trong Vite mode mock. Đã sinh lại type API.
- Bridge/UI: tự nhận duy nhất Oracle PCSC reader trên mọi frame và console; gỡ cả lựa chọn reader ở demo cũ. Vẫn giữ chọn ảnh thẻ. Không tự chọn JCIDE khi Oracle vắng mặt; dừng khi có nhiều Oracle reader.
- Kiểm tra trực tiếp web 5173 + backend 8001 + bridge 8766: F5 hai lần giữ cùng token/route/query/hash, cookie không đọc được qua document.cookie, lỗi backend tạm thời giữ URL và retry thành công, kết nối Oracle thật không nhập PIN, logout rồi F5 vẫn đăng xuất. Báo cáo `.runtime/session-reader-live.json` và ảnh `.runtime/reader-auto-live.png` (gitignore, không chứa bí mật).
- Kiểm chứng cuối: web lint/typecheck/build pass, 122 unit/component pass. Bộ 80 E2E có 79 pass và một test còn tìm badge Từ chối đã bỏ ở đợt tối giản; cập nhật test kiểm HTTP REJECTED/đóng dialog/không còn nút từ chối, chạy lại case đó pass. Backend full run 297 pass, 18 skip, một test bảo vệ tất cả route cần header/Origin cho endpoint cookie mới; giữ nguyên yêu cầu 401 khi thiếu cookie, cập nhật request kiểm thử và chạy lại cùng auth/frame: 16/16 pass, có thêm case Secure production. Ruff/mypy pass. `node --test tools/test_reader_auto.cjs`: 4/4 pass, gồm Oracle sau JCIDE, thiếu Oracle, nhiều Oracle và bỏ reader select nhưng giữ chọn ảnh thẻ. Các skip native vẫn cần biến opt-in như trước, không coi là đã chạy.

## Backend

- B0 — Hoàn thành nền tảng FastAPI, migration PostgreSQL, định dạng lỗi, correlation ID, idempotency, audit AES-GCM, bảo trì và `GET /health`.
- Kiểm tra B0 — Ruff và mypy pass. Pytest 8/8 trên PostgreSQL 16.16 thật. Alembic upgrade/check, CLI bảo trì và xuất OpenAPI đều pass.
- Docker Compose đọc cấu hình thành công. Docker Desktop trả lỗi 500 khi khởi động dịch vụ, nên các kiểm tra database chạy trên PostgreSQL 16.16 tạm trên loopback.
- B1 — Đã triển khai tài khoản, phiên, dự án, membership, phân quyền và CLI. Ruff, mypy, 12 test PostgreSQL 16, Alembic và OpenAPI đều pass.
- B2 — Đã triển khai chính sách và kho APK, môi trường, thiết bị, runner và dữ liệu seed. Ruff, mypy, 13 test PostgreSQL 16, Alembic và OpenAPI đều pass.
- B3 — Đã triển khai bản nháp, gửi duyệt, rút, từ chối, gửi lại và tạo rollback. Ruff, mypy, 14 test PostgreSQL 16, Alembic và OpenAPI đều pass. Kiểm tra hiệu lực approval sẽ nối vào B5.

- B4 — Đã triển khai registry, enrollment P-256, hạn khóa/PIN, hồ sơ, biên nhận và card_sim. Ruff, mypy, 15 test PostgreSQL 16, Alembic và OpenAPI đều pass.

- B5 — Đã triển khai challenge theo phiên, chữ ký P-256, counter, approval effective, hủy và resubmit có kiểm tra hiệu lực. Ruff, mypy, 19 test PostgreSQL 16, Alembic và OpenAPI đều pass.
- B6 — Đã triển khai prepare, runner commit/report, timeout UNKNOWN, history, CSV và audit. Test HTTP xác minh quyền Operator/runner và tranh chấp commit. E2E qua hai simulator thành công.
- B7 — Đã triển khai API v2, snapshot chính sách, duyệt đôi, approval group và khóa phát hành. Test tranh chấp freeze/commit pass.
- B8 — Đã triển khai so sánh APK, xác nhận bản so sánh trong challenge và kiểm chứng độc lập. Test APK sửa, rollback và chênh lệch permission pass.
- B9 — Đã triển khai hồ sơ/ảnh mã hóa, claim ticket, ledger, receipt và đối soát. Test retry, grant sai chủ/thẻ, receipt đến muộn và quota đồng thời pass.
- B10 — Đã bổ sung kiểm tra xác thực toàn bộ route, chống dùng lại counter, giới hạn receipt, backup/restore và tài liệu Windows. Ruff, mypy, 30 test PostgreSQL 16, Alembic upgrade/check và export OpenAPI pass. Xem docs/ACCEPTANCE.md cho kết quả E2E và các ca còn mở.
- Sửa sau review — Disable runner không còn khóa vĩnh viễn thiết bị có job STARTED/UNKNOWN và hủy job PREPARED của runner. Upload lại APK trùng hash không ghi đè tệp đang mở. Ruff, mypy, 31 test PostgreSQL 16 và export OpenAPI pass.

- BE1 (3 vai trò) — Thu gọn membership còn DEVELOPER và APPROVER. Migration `0013_three_roles` gộp OPERATOR và ghi audit mã hóa khi xóa AUDITOR. Seed dev theo ROLE_SPEC_3 mục 9. Các guard triển khai kiểm tra APPROVER trong giai đoạn chờ BE2.
- Kiểm tra BE1 — Ruff và mypy pass. Pytest 33/33 trên PostgreSQL `releasepass_test`, có kiểm thử upgrade/downgrade dữ liệu cũ, lỗi 422 và seed. Đã xuất lại OpenAPI.

- BE2 (3 vai trò) — Tập trung quyền vào `app/security/policy.py`. `/me` trả vai trò và capability theo dự án cùng quyền hệ thống của Admin, giữ `memberships` để tương thích. Prepare v1/v2 và runner commit kiểm lại quyền, approval, khóa phát hành và đối soát hạn mức trong giao dịch có khóa. Runner commit yêu cầu đúng người prepare còn APPROVER và đang hoạt động.
- Kiểm tra BE2 — Ruff và mypy pass. Pytest trên PostgreSQL `releasepass_test` có 229 test pass, gồm toàn bộ 33 test cũ, ma trận HTTP cho bảy tài khoản seed và các kịch bản nghiệm thu quyền 1–5. Có 7 ca `xfail` do endpoint archive APK thuộc BE3 và một cảnh báo deprecation từ Starlette TestClient. Đã xuất và kiểm tra hợp đồng OpenAPI.

## Web

- W1 (08/12/2026) — Sinh lại type từ OpenAPI. Menu và quyền dùng capability theo dự án đang chọn và capability toàn hệ thống. Bộ chuyển dự án hiển thị vai trò, làm mới cache và đóng ngữ cảnh ký/chọn APK. Form thành viên hiển thị dự án đích và hai lựa chọn Developer/Approver.
- W1 — MSW dùng bảy tài khoản theo ROLE_SPEC_3 và mô phỏng 403 khi tự duyệt, tự triển khai hoặc chạy sai người chuẩn bị. Menu có deep link Đổi PIN và Biên nhận dưới Thẻ của tôi. Trang Đổi PIN tiếp tục hướng dẫn thao tác trong app ReleasePass.
- Kiểm tra W1 — gen:api, lint, typecheck, build đạt. Vitest 73/73 trong 11 tệp, gồm 7 snapshot menu. Rollup báo cảnh báo về chú thích trong Zod. Playwright mock trên Edge đạt 36/39 ở lượt đầu, ba ca còn lại đạt khi chạy lại, trong đó ca quorum cần cập nhật tên mục Giám sát triển khai. Chromium mặc định chưa có binary. Chưa chạy E2E với backend thật.

- Phase 0 — Hoàn thành nền tảng React 18, TypeScript strict, Vite, Tailwind và shadcn/ui. Cấu hình router, TanStack Query, form, MSW, test và proxy `/api`.
- OpenAPI B0 chỉ có health và schema lỗi. Đã sinh type và ghi hợp đồng tạm cho các endpoint nghiệp vụ trong `web/docs/API_ASSUMPTIONS.md`. Mock Phase 0 có health.
- Đã áp dụng UI UX Pro Max 2.15.0 cho token nền và ghi hướng thiết kế trong `web/docs/DESIGN_SYSTEM.md`. `clsx`, `tailwind-merge` và `class-variance-authority` hỗ trợ quy ước component shadcn/ui.
- Kiểm tra — gen:api, lint, typecheck, build pass. Vitest 9/9. Playwright 1/1 với Microsoft Edge có sẵn.
- Phase 1 — Hoàn thành đăng nhập, đăng xuất, phiên bộ nhớ, điều hướng và phân quyền, dashboard theo dự án, lỗi có mã tra cứu và banner bảo trì. MSW có đủ tám tài khoản seed. Các màn hình nghiệp vụ sau Phase 1 có route và trang chờ.
- Giả định Phase 1 — Dashboard tổng hợp từ các API danh sách. Phiên và bộ đếm đăng nhập sai của MSW nằm trong bộ nhớ trang.
- Kiểm tra Phase 1 — lint, typecheck và build pass. Vitest 23/23, Playwright 12/12 trên Microsoft Edge.
- Phase 2 — Hoàn thành bảy màn hình chỉ đọc: kho APK, danh sách và chi tiết yêu cầu, triển khai, lịch sử và rollback, thẻ, biên nhận. Dùng API qua MSW, dữ liệu APK fixture trong repo và tải tệp qua Bearer.
- Giả định Phase 2 — Lịch sử chi tiết dùng các mốc thời gian từ API hiện có. Dữ liệu chuyển trạng thái từng bước cần hợp đồng request events. Triển khai poll mỗi 10 giây khi tab hiển thị.
- Kiểm tra Phase 2 — lint, typecheck và build pass. Vitest 50/50, có dữ liệu, trạng thái rỗng và 403 cho cả bảy màn hình. Playwright 13/13 trên Microsoft Edge, kiểm tra tải APK đúng SHA-256 và CSV có Bearer.
- Phase 3 — Hoàn thành upload APK có tiến trình, tạo/sửa bản nháp, gửi duyệt, rút, gửi lại và tạo rollback từ lượt triển khai cũ. Retry thủ công giữ key và body. Lỗi 422 gắn vào trường, conflict revision tải lại và mở dialog.
- Giả định Phase 3 — MSW chỉ nhận các APK fixture hợp lệ, dữ liệu ghi và bản ghi replay sống trong bộ nhớ trang. Rollback kiểm tra lượt đã cài hiện hành của cùng thiết bị. Xem web/docs/API_ASSUMPTIONS.md.
- Kiểm tra Phase 3 — lint, typecheck và build pass. Vitest 53/53. Playwright 17/17 trên Microsoft Edge, gồm upload và lỗi policy, tạo/gửi/rút, rollback, 422, revision cũ, chặn tự duyệt và replay.
- Phase 4 — Hoàn thành hàng chờ Approver, từ chối có lý do, handoff ký/hủy duyệt và triển khai, prepare có Idempotency-Key, polling theo phiên và trạng thái, hủy duyệt khẩn cấp và đánh dấu UNKNOWN. Job UNKNOWN khóa prepare và giữ đúng mã để đối soát.
- Giả định Phase 4 — Operator chọn runner đã gán cho thiết bị. Mô phỏng app chỉ có trong dev mock, dữ liệu được giữ trong tab khi đổi tài khoản. Hợp đồng ghi ở web/docs/API_ASSUMPTIONS.md.
- Kiểm tra Phase 4 — lint, typecheck và build pass. Vitest 54/54, Playwright 20/20 trên Microsoft Edge. Đã kiểm tra luồng từ Developer đến triển khai thành công có hash trong lịch sử và bản build thường không chứa simulator.
- Phase 5 — Hoàn thành quản trị người dùng, dự án và vai trò, APK policy, môi trường/thiết bị/runner, registry thẻ và audit. Token runner chỉ hiển thị trong dialog tạo mới. Trạng thái thu hồi hệ thống và đồng bộ thẻ hiển thị riêng.
- Giả định Phase 5 — Thành viên và runner dùng feature flag theo hợp đồng tạm. Mock audit ghi sự kiện quản trị và loại bỏ thông tin đăng nhập. Đổi mật khẩu, cấp is_admin và trạng thái sao lưu có ghi chú chưa hỗ trợ.
- Kiểm tra Phase 5 — lint, typecheck và build pass. Vitest 54/54, Playwright 24/24 trên Microsoft Edge. Test xác nhận chặn non-admin ở cả route và API, bảo vệ tài khoản hiện tại và xóa token khỏi dialog sau khi đóng.
- Phase 6 — Hoàn thành hồ sơ và ảnh qua API có kiểm quyền, hạn mức và ledger, cấp/hủy khoản cấp, so sánh APK, kiểm chứng độc lập, duyệt đôi và khóa phát hành theo dự án. Các màn hình mở rộng chạy MSW theo feature flag.
- Giả định Phase 6 — Duyệt đôi dùng /v2 và approval_group_id, luồng một người giữ hợp đồng hiện hành. Mock dùng bằng chứng ký giả lập và kiểm tra SHA-256 trên byte của APK mẫu. Hợp đồng tạm cập nhật tại web/docs/API_ASSUMPTIONS.md.
- Kiểm tra Phase 6 — lint, typecheck và build pass. Vitest 66/66, gồm đủ 11 lỗi mở rộng và ca tắt flag. Playwright 31/31 trên Edge, gồm ảnh blob, hạn mức, khoản cấp, kiểm chứng bản sao, 0/2 đến 2/2 và freeze/unfreeze.
- Phase 7 — Hoàn thành nghiệm thu web với MSW qua giao diện và HTTP trực tiếp. Đã kiểm tra quyền dự án, trạng thái duyệt, revision, retry giữ key/body sau khi mất phản hồi, sao lưu 503, hết phiên 401, freeze, duyệt đôi, kiểm chứng APK và hạn mức. Đã sửa cuộn ngang ở bảng APK tại 768px và thứ tự kiểm tra quyền, freeze, trạng thái khi mock app chạy lượt triển khai.
- Kiểm tra Phase 7 — Lint, typecheck và build thành công. Vitest 66/66, Playwright 40/40 trên Microsoft Edge. Kiểm tra nhãn, focus bàn phím, tương phản nút đăng nhập và bố cục ở 768px, 1280px. Rà soát mã web và bundle production về lưu token, bridge, ô nhập PIN và chuyển đổi số nguyên lớn.
- Phase 8 — Đã sinh lại type OpenAPI B10, chuyển endpoint đã công bố khỏi nhóm giả định, bật tính năng mở rộng với backend thật và polling trạng thái chờ duyệt qua API. Chế độ lab kiểm chứng APK bản sao có cờ VITE_VERIFICATION_LAB.
- Kiểm tra Phase 8 — gen:api, lint, typecheck, build pass. Vitest 66/66, Playwright mock 40/40 và Playwright thật 2/2 trên Microsoft Edge. Suite thật chạy FastAPI, PostgreSQL 16 và hai simulator trên schema riêng, xác minh SHA-256 trong lịch sử và chặn tự duyệt, Operator sai, freeze và duyệt đôi 1/2.
- Giao diện — Đổi theme sang sidebar tối, màu nhấn vàng đồng và nền kem theo mockup đã duyệt. Thêm font Be Vietnam Pro tự host qua @fontsource/be-vietnam-pro (OFL) để hiển thị đủ dấu tiếng Việt mà không gọi Google Fonts. Tổng quan có 4 chỉ số, biểu đồ lượt cài hoàn tất 7/30 ngày và donut trạng thái yêu cầu, tất cả tính từ API hiện có. Không thêm ô PIN hay ký trên web, bước ký vẫn là handoff sang app.
- Kiểm tra giao diện — lint, typecheck và build pass. Vitest 66/66, Playwright mock 40/40 trên Microsoft Edge.
- Việc còn mở — Nghiệm thu với applet, bridge, runner và Emulator thật, gồm archive trước lần ký 33, mất nguồn và đối soát sau restore.

## 3 role — mốc xuất phát

### Kết quả lệnh

Chạy ngoài sandbox Codex ngày 08/12/2026, PostgreSQL 16 qua `docker compose` (cổng 5432), nhánh `three-roles`.

| Phạm vi | Lệnh | Kết quả |
| --- | --- | --- |
| Backend | `uv sync` | Đạt (70 package) |
| Backend | `uv run alembic upgrade head` | Đạt, revision `0012 (head)` |
| Backend | `uv run ruff check .` | Đạt |
| Backend | `uv run mypy app` | Đạt, 59 file |
| Backend | `uv run pytest` | 31 passed, 1 warning (57,6 s) |
| Web | `npm run lint` | Đạt |
| Web | `npm run typecheck` | Đạt |
| Web | `npm test` | 10 file, 66/66 passed |

Ghi chú môi trường: trong sandbox `workspace-write` của Codex trên Windows, `uv` không đọc được Python 3.12 do uv quản lý tại `%APPDATA%\uv\python` (OS error 5) và không ghi được cache tại `%LOCALAPPDATA%\uv\cache`. Cache đặt tại `.cache/` trong repo (đã gitignore); Python vẫn cần chạy Codex với quyền đọc thư mục đó.

### Tham chiếu vai trò cũ

Có 22 dòng trong mã nguồn, migration, test, mock và kiểu sinh từ OpenAPI. Không có kết quả trong `tools/`.

- `backend/app/cli.py:30`
- `backend/app/cli.py:31`
- `backend/app/models/accounts.py:17`
- `backend/app/models/accounts.py:18`
- `backend/app/routers/deployments.py:83`
- `backend/app/routers/deployments.py:134`
- `backend/app/routers/deployments.py:141`
- `backend/migrations/versions/0002_accounts.py:51`
- `backend/tests/test_approvals.py:64`
- `backend/tests/test_cards.py:33`
- `web/src/auth/permissions.ts:44`
- `web/src/auth/permissions.ts:46`
- `web/src/components/WorkspaceLayout.tsx:131`
- `web/src/features/admin/ProjectsPage.tsx:15`
- `web/src/features/dashboard/DashboardPage.tsx:84`
- `web/src/features/handoff/DeploymentActions.tsx:31`
- `web/src/mocks/admin-handlers.ts:10`
- `web/src/mocks/handlers.ts:475`
- `web/src/mocks/handlers.ts:634`
- `web/src/mocks/seed.ts:26`
- `web/src/mocks/seed.ts:27`
- `web/src/types/generated/api.ts:2564`


## BE3 — Tài khoản, APK và danh sách

- Backend thêm đổi mật khẩu bằng Argon2 với bộ đếm nhập sai dùng chung với đăng nhập, giữ phiên gọi và thu hồi các phiên khác. Thêm chi tiết người dùng cho Admin và bộ lọc/phân trang trên `GET /users`.
- Migration `0014` lưu trạng thái archive của APK. Archive/restore có Idempotency-Key, audit và hỗ trợ `expected_version` khi client cần kiểm tra phiên bản. Một yêu cầu chưa kết thúc chặn archive với `ARTIFACT_IN_USE`. APK đã archive chặn tạo/sửa yêu cầu với `ARTIFACT_ARCHIVED`. Tệp APK vẫn tải được theo quyền đọc dự án.
- `GET /projects/{project_id}/artifacts` mặc định ẩn APK đã archive. `GET /v2/release-requests` hỗ trợ lọc và trả `{items,total}`. Tham số `status` của danh sách yêu cầu có thể lặp. `GET /deployments` lọc theo dự án, người prepare và trạng thái, kèm tên thiết bị, nhãn APK và username người prepare.
- Ruff và mypy đạt. Đã xuất lại OpenAPI. Nhóm test HTTP tập trung đạt 12 ca, gồm 5 ca mới và 7 ca phân quyền archive.
- Toàn bộ pytest trên PostgreSQL đạt 241 ca, 1 cảnh báo deprecation của Starlette TestClient (9 phút 24 giây). Lần chạy thành công dùng thư mục tạm trong repo và tắt cache pytest do Windows từ chối truy cập thư mục tạm mặc định.

## BE4 — Registry thẻ, đồng ý sửa hồ sơ, hạn mức và công việc

- Backend thêm bộ lọc và thông tin chủ thẻ cho registry Admin. Migration `0015` lưu phiên sửa hồ sơ và ảnh mã hóa. Chủ thẻ ký bằng phiên đăng nhập của mình. Backend áp dụng thay đổi, ghi counter và đóng phiên trong cùng giao dịch. Mã nhân viên được giữ nguyên.
- Hai danh sách khoản cấp hạn mức áp dụng quyền Admin hoặc phạm vi chủ thẻ. Work-summary dùng `COUNT` trong PostgreSQL theo quyền đọc dự án và dữ liệu cá nhân của người gọi.
- Ruff, mypy và xuất OpenAPI đạt. Toàn bộ pytest trên PostgreSQL đạt 245 ca trong 9 phút 39 giây, có 1 cảnh báo deprecation từ Starlette TestClient. Nhóm kiểm thử HTTP tập trung đạt 5 ca.
- Bản vá lệnh `confirm-profile-change` trong `.cache/be4-card-sim.patch` đã qua Ruff, kiểm tra ký và gửi lại khi mất phản hồi, và xác nhận thành công qua FastAPI/PostgreSQL. Windows từ chối ghi `tools/card_sim/__main__.py`, nên bản vá chưa được áp dụng vào tệp chính.

## BE5 — Nghiệm thu backend ba vai trò

| Kịch bản | Test HTTP | Kết quả |
| --- | --- | --- |
| 1. Hai dự án và capability theo membership | `test_01_project_capabilities` | Đạt |
| 2. Developer upload APK, các action ký, nhận quota, prepare, commit và quản trị trả 403 | `test_02_developer_upload_and_direct_denials` | Đạt |
| 3. Approver ký, prepare và chạy đến SUCCEEDED; từ chối upload, tạo yêu cầu và quản trị | `test_03_approver_sign_prepare_and_run` | Đạt |
| 4. Chặn requester tự duyệt/tự cài, Admin thuần và người commit sai phạm vi | `test_04_requester_and_pure_admin_cannot_sign_or_deploy` | Đạt |
| 5. Nhận quota riêng, đổi PIN giữ dữ liệu, đọc lại theo Card ID và chặn sai chủ | `test_05_quota_claim_and_pin_preserve_card_data` | Đạt với simulator và API; không dùng thẻ thật |
| 6. Revoke, freeze, quorum, hết hạn, sai APK, replay, phiên hết hạn, revision 409 và UNKNOWN | `test_06_revision_and_revoked_approval_block_deployment`, `test_03_approver_sign_prepare_and_run`, `test_card_state_blocks_challenge`, `test_challenge_is_session_bound_and_signature_checked`, `test_expired_session_and_logout`, `test_request_permissions_revision_and_replay`, hai test commit bên dưới | Đạt |
| Đồng thời: commit và freeze | `test_two_distinct_approvals_and_freeze_commit_race` | Đạt |
| Đồng thời: hai commit cùng approval | `test_runner_commit_consumes_approval_once_and_checks_ownership` | Đạt |
| Đồng thời: hai chữ ký cùng counter; hai khoản chi khi số dư là 1 | `test_concurrent_signs_cannot_double_spend_or_reuse_counter[same-counter]`, `[last-quota]` | Đạt cả hai |

- Windows từ chối ghi vào `tools/card_sim/` và `tools/runner_sim/`. [Bản vá simulator](simulators-3-roles.patch) chuyển nhận quota sang `/me/quota` và thêm `--approver-user` với alias cũ ẩn. `git apply --check` thành công. Trên bản sao đã áp dụng bản vá, `appr1` nhận quota, ký, prepare và run đến `SUCCEEDED`; ca đổi PIN và kiểm tra cả hai cờ CLI cũng đạt.
- Ruff backend, script E2E và hai simulator kiểm tra đạt. Ruff khi quét toàn bộ `tools/` báo một lỗi E501 ở `tools/apk_fixtures/build_fixtures.py:190`. Mypy đạt trên 61 tệp nguồn. Xuất OpenAPI thành công, nội dung hợp đồng giữ nguyên.
- Toàn bộ pytest trên PostgreSQL đạt 253 ca trong 10 phút 28 giây, với một cảnh báo deprecation của Starlette TestClient. Chạy lại riêng hai ca ký đồng thời sau khi bổ sung kiểm tra mã lỗi và lý do từ chối, cả hai đạt.
- Tìm kiếm phân biệt hoa thường không thấy `OPERATOR` hoặc `AUDITOR` trong `backend/app` và `tools/`. Migration lịch sử và các test bảo vệ tương thích vẫn dùng tên role cũ.

## Web — Nghiệm thu ba vai trò

| Kịch bản | Spec | Kết quả |
| --- | --- | --- |
| §6.1 Hai dự án, hai tài khoản, capability và menu theo dự án | `e2e/acceptance.spec.ts` | Đạt |
| §6.2 Developer tải APK, gửi yêu cầu, bị cấm ký/prepare. Phần real kiểm thêm gọi HTTP để run, claim và quản trị | `e2e/developer.spec.ts`, `e2e/acceptance.spec.ts`, `e2e-real/release.spec.ts` | Đạt |
| §6.3 Approver nhận yêu cầu, ký, prepare/run. Upload, tạo yêu cầu và quản trị bị chặn | `e2e/handoff.spec.ts`, `e2e/acceptance.spec.ts`, `e2e-real/release.spec.ts` | Đạt |
| §6.4 Requester kiêm Approver không tự duyệt/tự cài. Admin thuần không có quyền upload/ký/prepare | `e2e/developer.spec.ts`, `e2e/acceptance.spec.ts` | Đạt |
| §6.5 Nhận hạn mức riêng, kết nối theo Card ID, đổi PIN, sai chủ thẻ, commit sai preparer hoặc mất vai trò | `e2e/extended.spec.ts`, `e2e/handoff.spec.ts`, `e2e/admin.spec.ts`, `e2e/acceptance.spec.ts` | Đạt |
| §6.6 Revoke, freeze, quorum, hết hạn, APK khác, replay, phiên hết hạn, revision 409, UNKNOWN | `e2e/acceptance.spec.ts`, `e2e/developer.spec.ts`, `e2e/foundation.spec.ts`, `e2e/handoff.spec.ts` | Đạt |
| §8.9.4 Tạo tài khoản, gán membership, tạo ảnh Oracle trống, cấp thẻ, đăng nhập chủ, kết nối, đổi PIN. Thử ảnh thẻ đã cấp cho người khác, sai chủ và thẻ khóa | `e2e/admin.spec.ts` | Đạt trên bridge mock |
| §8.9.5 Nhận hạn mức, ký và điều hướng đến prepare/run. Rollback bắt đầu từ lịch sử, ký lượt duyệt mới, prepare và chạy đến thành công | `e2e/handoff.spec.ts`, `e2e/developer.spec.ts` | Đạt trên mock |
| §8.9.6 Menu Admin, Developer, Approver và multi-role không lặp liên kết | `e2e/foundation.spec.ts` | Đạt |
| §7.10, §8.9.3–7 Route chính tại 1440/1280/768/390 px, bố cục tương đương zoom 200%, điều hướng bằng bàn phím, focus trở về nút mở drawer/dialog, phản hồi qua vùng live | `e2e/accessibility.spec.ts`, `e2e/admin.spec.ts` | Đạt cả tám tổ hợp sau khi sửa tràn ngang ở Audit |
| PostgreSQL và FastAPI thật, `appr1` ký bằng `card_sim`, prepare qua web, chạy bằng `runner_sim`, API trả `SUCCEEDED`; `dev1` nhận 403 với các thao tác cấm | `e2e-real/release.spec.ts` | Đạt |

- Ma trận bố cục mô phỏng zoom 200% bằng viewport CSS bằng một nửa và DPR 2 trong Chrome. Kiểm tràn ngang ở cấp tài liệu và mép các nút ngoài bảng có vùng cuộn riêng. Các ca bàn phím và focus thao tác trực tiếp trên drawer tải APK, drawer điều hướng và dialog.
- Quét bundle và nguồn web. Ô mật khẩu phục vụ xác thực tài khoản; chuỗi `id:"pin"` thuộc metadata cột/tab. PIN được xử lý trong iframe BridgeFrame. Kiểm thử sau đăng nhập không thấy token phiên trong localStorage, sessionStorage hoặc URL. `BridgeFrame.test.tsx` xác nhận kiểm origin, cửa sổ nguồn, kiểu/phiên bản, flow và operation ID trước khi đối soát.
- Bỏ nhánh handoff nhận quota đã được BridgeFrame thay thế và màn hồ sơ độc lập đã được tích hợp vào Thẻ của tôi. Hướng dẫn và simulator triển khai vẫn được gọi trong luồng run. Các ca chặn nhận quota sai chủ/thẻ hoặc replay vẫn dùng mock HTTP.

| Lệnh trong `web/` | Kết quả lần chạy kiểm chứng |
| --- | --- |
| `npm run lint` | Đạt |
| `npm run typecheck` | Đạt |
| `npm run test` | 88/88 ca trong 18 file |
| `npm run build` | Đạt. Vite cảnh báo chunk JS 599 kB sau minify |
| `npm run test:e2e -- --workers=2` | 65/65 ca với kênh Chrome có sẵn |
| `npm run test:e2e:real` | 2/2 ca với kênh Chrome có sẵn |

Lần chạy đồng thời các bộ test gặp timeout trên Windows. Lần chạy tuần tự xác nhận kết quả ở trên. Playwright để lại tiến trình Vite/Uvicorn trong môi trường này, nên đã dừng các tiến trình do lần chạy test tạo ra. Watchdog backend ghi `ProgrammingError` lúc teardown sau khi schema test bị xóa. Hai ca real đã qua trước thời điểm đó.

### Còn mở

- Nghiệm thu Oracle/PCSC với bridge và thẻ thật, gồm cấp thẻ, PIN, hạn mức, chữ ký và đối soát biên nhận.
- Nghiệm thu runner/ADB trên thiết bị thật, gồm triển khai, rollback và xử lý job UNKNOWN.


## Tích hợp main với Oracle và Android — 11/12/2026

### Backend

- Port adapter Oracle V3, descriptor TLV và biên nhận native vào main ba vai trò; giữ centralized policy, cấm tự ký/tự triển khai, bind người chuẩn bị và approval dùng một lần.
- Khôi phục mã hóa trường nhạy cảm bằng khóa cũ; migration native mới và công cụ chuyển lineage legacy có kiểm tra ciphertext, cấu trúc, số lượng/hash của 37 bảng. Chỉ chuyển bản sao DB; DB gốc chưa thay đổi.
- Bổ sung API thẻ cá nhân và owner consent cho hồ sơ Admin. Cấp thẻ dùng lại Enrollment ID mới, stage hồ sơ/ảnh mã hóa rồi cá nhân hóa Oracle thật.
- Ruff/mypy đạt; toàn bộ 296 kiểm thử đạt, gồm native Oracle trên ảnh thẻ cô lập.

### Web

- Khung bridge thật cho kết nối/cấp thẻ/PIN/quota/ký/hủy/hồ sơ/triển khai; handshake kiểm origin/source/flow/op, phiên chỉ trong RAM, PIN ở iframe cục bộ.
- Sửa proxy backend 8001, chọn đúng đầu đọc Oracle thay vì JCIDE; API cá nhân không gọi registry Admin. Stage hồ sơ/ảnh ở chế độ thật, xử lý click trong iframe sandbox và lưu trữ biên nhận sau ACK.
- 90 unit và 65 E2E đạt; lint/typecheck/build đạt. Nghiệm thu trình duyệt thật đã cấp thẻ, nhận quota, đổi PIN, ký Oracle, cài APK, xác nhận hồ sơ và archive.

### Android và vận hành

- App live đã cài trên Pixel_7. 196 unit đạt; build/lint đạt. Nghiệm thu trong Android thật v1 → v2 → rollback, hồ sơ/quota/PIN/archive, và các thao tác trên màn hình đều đạt.
- Pixel_7 tăng userdata 100 MiB và mở rộng filesystem, giữ mọi package cũ, trở lại Android gốc/SELinux Enforcing.
- Task 21h tự chạy, backup DB gốc và clone mã hóa trên D/E, có NVM và kiểm tra phục hồi. Retention tách riêng hai bộ.
- Chi tiết: [hướng dẫn tích hợp](ORACLE_MAIN_INTEGRATION.md), [báo cáo nghiệm thu](INTEGRATION_ACCEPTANCE_20261211.md).
- Chưa chuyển DB gốc, chưa commit/push các thay đổi. Bước chuyển DB gốc bị xét duyệt chặn, cần xác nhận riêng sau nghiệm thu.

## Rà soát lại luồng liên thông · 11/12/2026, buổi tối

### Backend

- Chạy lại 296 ca trên PostgreSQL test và Oracle cô lập: đạt; Ruff/mypy đạt. Không đổi schema/API trong đợt rà soát này.
- Dự án/thẻ/APK mới đã chạy Android v1 → v2 → rollback; React hiển thị đủ các deployment Android và tiếp tục triển khai v2 trên cùng backend.

### Web

- 90 unit đạt; lint/typecheck/build đạt. 64 E2E đạt lượt đầu; một ca timeout tải trang đăng nhập chạy lại riêng đạt, đủ 65 ca. Giữ log lần lỗi.
- Thử React thật với Oracle: cấp thẻ, hồ sơ/ảnh, PIN, hạn mức, ký, cài APK, xác nhận hồ sơ, archive và đọc lịch sử Android.

### Android

- Sửa số lượt PIN hiển thị sau nhập sai/nhập đúng; sửa đăng xuất nhả đầu đọc trước khi xóa token. Thêm kiểm tra lỗi bridge không chặn đăng xuất và phản hồi cũ không xóa phiên mới.
- Bản sửa cuối: 200 unit đạt, build/lint đạt (0 lỗi, 79 cảnh báo). UI thật đăng xuất/đăng nhập/kết nối lại hai lần liên tiếp đạt sau khi restart NVM; đọc đúng hồ sơ/PIN/số dư. Đọc APK thực tế từ Emulator khớp SHA-256 v2; đã mở APK mẫu.
- Báo cáo mới, ID deployment và phạm vi từng lớp test: [E2E_REVIEW_20261211.md](E2E_REVIEW_20261211.md).

## Web · Phân trang toàn bộ danh sách · 14/12/2026

- Thống nhất mặc định 10 mục/trang cho bảng, danh sách mobile, timeline và các danh sách phụ; chỉ hiện điều hướng khi có hơn một trang. Chuẩn hóa Trang trước/Trang sau, số trang và tổng số khi API cung cấp.
- Các vùng: tài khoản, dự án/thành viên/vai trò, thẻ/khóa/lịch sử thẻ, APK, yêu cầu/hàng chờ, triển khai/lịch sử thiết bị, khoản cấp/giao dịch, biên nhận, audit, thiết bị/runner và chính sách môi trường. Biểu đồ/menu/ô chọn dữ liệu giữ đúng vai trò của chúng.
- Giữ phân trang server cho các API đã hỗ trợ. Các API trả mảng không có total lấy dư 1 mục để tránh trang thừa tại mốc 10/20. Không phân trang hai lần. Bộ lọc về trang đầu, client list tự lùi khi mất trang cuối; tổng hợp và kiểm tra nghiệp vụ vẫn dùng toàn bộ dữ liệu.
- Không sửa backend, API, app Android hoặc dữ liệu DB trong task này. Chi tiết: [web/docs/PAGINATION.md](../web/docs/PAGINATION.md).
- Kiểm chứng cuối: lint/typecheck/build đạt; **109 unit đạt**. **67 E2E đạt** qua lượt đầy đủ 66 ca đạt và một ca layout 1440px/200% chạy lại riêng đạt. Hai ca mới kiểm tra 21 tài khoản thành 10/10/1 trên 1440px và 390px.
- Đọc thử web thật: danh sách tài khoản/thẻ/audit có 10 dòng và chuyển trang/quay lại đúng; 4 dự án không hiện pager. Bằng chứng `.runtime/pagination-live-report.json`; log unit `pagination-web-unit-verified.log`, E2E `pagination-web-e2e-final.log`/`pagination-web-e2e-retry.log`, build `pagination-web-build-final.log`.

## 2026-12-14 — Trạng thái thẻ, cache web, vòng đời tài khoản và UI Thẻ của tôi

### Backend

- Thêm `/admin/overview` để trả số liệu toàn hệ thống và 5 sự kiện audit metadata; không tải toàn bộ danh sách thẻ/người dùng chỉ để đếm. Cảnh báo 14 ngày xét khóa hiện tại và thẻ ACTIVE, không đếm trùng người có nhiều membership.
- Thêm reset-password và archive tài khoản dành riêng Admin, có Idempotency-Key. Reset dùng Argon2id, kiểm khác mật khẩu cũ, thu hồi tất cả phiên và chỉ audit lý do. Archive giữ lịch sử/ID/tên, chặn đăng nhập/kích hoạt lại/gán vai trò mới, thu hồi thẻ tại backend.
- Migration `0017` đã áp dụng vào `releasepass_upgrade_20261211`, không sửa database `releasepass_original`. Trước migration đã backup mã hóa AES-256-GCM trên D và E, khôi phục thử đạt: 1.115 file, 16 users, 15 cards; archive `rpstack-20261214T150248-0b70a43c.rpsys` trong `backups/full/synchronized/integration` và bản mirror E.
- Bridge bổ sung frame quan sát chỉ đọc và endpoint `/card-console/status`: không gửi APDU, không kết nối/ngắt thẻ, phân biệt reader available/connected/busy/missing/error. Việc kết nối thật vẫn đi qua frame thao tác riêng.
- Kiểm chứng: ruff đạt; mypy đạt (74 file); suite backend **288 passed, 13 skipped**. 13 ca native opt-in không được bật trong lượt này. Sau bổ sung chặn authenticate/login cho archived user, chạy lại nhóm tài khoản **6 passed**.

### Web

- Bỏ Tổng quan cho Developer/Approver. Developer vào Yêu cầu phát hành; Approver vào Chờ duyệt; Admin giữ Tổng quan với KPI toàn hệ thống, cảnh báo và hoạt động gần đây, không có nút tạo nhanh.
- Thẻ của tôi: hình thẻ từ dữ liệu thật, nhóm kết nối và hạn PIN/khóa riêng, thông tin kỹ thuật thu gọn. Có Thông tin thẻ / Hồ sơ / PIN & bảo mật / Biên nhận. Bỏ Đổi PIN/Biên nhận khỏi sidebar; giữ Hạn mức ký riêng. Đường dẫn biên nhận cũ chuyển hướng tương thích. Hồ sơ vẫn có ảnh tải bằng Bearer và URL blob.
- Chỉ một chip dịch vụ thẻ toàn cục, lấy trạng thái frame đã kiểm origin/source/operation thay vì gán unknown/online cố định. Reader nhận diện không đồng nghĩa đã xác thực PIN. Không cho Developer dò đầu đọc không thuộc nghiệp vụ.
- Cache bộ nhớ 15 giây cho dữ liệu thường và 30 giây cho danh mục; giữ đọc mới cho quyền/thẻ/kiểm soát/xác minh/quyết định; bỏ invalidation hàng loạt khi đổi dự án. Kiểm tra web thật: quay lại danh sách người dùng ngay không phát sinh thêm request danh sách (0 bổ sung); logout xóa cache.
- Admin → Người dùng → Chi tiết có Đặt lại mật khẩu, Xóa tài khoản, lọc Đã xóa và hướng dẫn quên PIN. Admin không xem được mật khẩu/PIN cũ. Không thêm APDU reset PIN: quên/khóa PIN xử lý bằng thu hồi và cấp thẻ mới, không khẳng định khôi phục dữ liệu thẻ cũ khi mất PIN.
- Kiểm chứng cuối: lint/typecheck/build đạt; **113/113 unit/component tests** đạt. Đã chạy toàn bộ 70 ca E2E (69 đạt, 1 phát hiện ảnh bị ẩn khi chuyển tab); sau sửa ảnh đã chạy lại **11 ca extended/account/navigation đạt**, gồm ca ảnh đó, cùng **15 ca accessibility/responsive đạt** ở 390–1440px và zoom 200%. Không còn lỗi kiểm thử chưa xử lý. Build còn cảnh báo kích thước bundle trên 500 KiB, không chặn build; thay đổi cache giảm gọi API, không tuyên bố đã tách toàn bộ bundle.
- Kiểm chứng web thật 5173: Approver vào inbox, Card ID đúng tài khoản, chỉ một chip dịch vụ, menu/tab đúng, desktop/mobile không tràn. Oracle PC/SC thật: nhận diện reader → SELECT/đọc danh tính → trạng thái connected → ngắt kết nối → available, không nhập PIN hoặc sửa dữ liệu thẻ. Web/backend/bridge đều HTTP 200; provider Oracle JCDK Simulator 26.0 / windows-pcsc / host_side_card_signing=false.
- Không sửa applet, thư mục labs hoặc Android trong đợt này. Không commit/push vì chưa có yêu cầu mới.

## 2026-12-14 — Admin đặt lại PIN cùng thẻ, tài khoản riêng và tối ưu điều hướng

### Applet/bridge/backend

- Applet thêm capsule key được mã hóa AES-CBC/CMAC bằng wrapping key riêng từ bí mật thẻ, cùng challenge HMAC + ECDSA. `80 77` nhận PIN mới cục bộ, phát request đã ký; `80 78` kiểm vé authority và mã hóa lại bản ghi trên cùng thẻ. PIN/capsule/bank/generation chuyển atomically; rollback trước commit giữ PIN cũ, sau commit giữ PIN mới. Xóa PIN khỏi scratch response; không thêm APDU xuất PIN/khóa dữ liệu.
- Khôi phục dùng đúng Admin, đúng phiên, thẻ, chủ thẻ, current key và generation. Backend chỉ nhận commitment có HMAC/nonce/chữ ký, không nhận PIN hoặc hash trực tiếp của PIN. Có lý do, audit không chứa PIN. Giữ CardId, ECDSA key, quota, counter, ảnh, hồ sơ và receipt. Backend kết thúc phiên thẻ và vô hiệu hóa approval/challenge chưa sử dụng. Có ký lại receipt và đối chiếu sau mất phản hồi, không reset lặp.
- Hỗ trợ được quảng bá qua capabilities[11]=1. Đã build CAP riêng `build/card-recovery`, tạo slot mới ưu tiên CAP này; slot cũ giữ CAP/NVM ghim riêng, không bị đổi. Thẻ cũ báo rõ PIN_RECOVERY_UNSUPPORTED, không tự có recovery sau khi đổi web. Đây là giới hạn tương thích cần trình bày đúng. Chi tiết API, mật mã và hướng dẫn ở `docs/PIN_RECOVERY.md`.
- Kiểm chứng cuối applet: **42 passed**, gồm hồi quy V3 và 2 ca mất điện trước/sau commit trên Oracle native, dùng ảnh thử riêng. Backend: ruff đạt, mypy đạt (75 file); suite **289 passed, 15 skipped** (native opt-in không bật trong lượt full). Chạy riêng với native opt-in và CAP cuối: **3 passed**, gồm quyền/session/proof, khóa PIN 3 lần rồi reset giữ dữ liệu sau restart, và reset bằng frame trình duyệt Oracle thật. API capabilities tương thích cả response 11/12 byte.
- Không ghi đè, xóa hoặc cá nhân hóa lại thẻ người dùng trong kiểm thử; không đổi schema DB trong đợt này. Chỉ nạp lại backend/bridge để dùng mã mới.

### Web

- Bỏ chip Dịch vụ thẻ và observer iframe theo yêu cầu. Bỏ Thông tin kỹ thuật khỏi trang Approver. Khung Oracle có nhãn/ô/nút căn cùng hàng, responsive, chiều cao theo nội dung; không cố định 25rem. Resize message kiểm origin/source/flow/operation trước khi áp dụng và giới hạn chiều cao.
- Admin → Quản lý thẻ → Chi tiết → Khôi phục PIN: nhập lý do rồi mở frame reset-pin. PIN mới/nhập lại ở frame cục bộ; React không có input PIN và không gọi bridge trực tiếp. Lỗi thẻ cũ chưa hỗ trợ được hiển thị rõ, không giả thành công.
- Thêm `/account` cho cả Admin/Developer/Approver: username, trạng thái, dự án/vai trò và đổi mật khẩu. Sidebar có Tài khoản; bỏ hai mục trùng trong dropdown góc phải, chỉ giữ tên/Đăng xuất.
- Tối ưu: chia bundle theo trang (lazy), Suspense trong Outlet giữ layout, cache thường 30 giây trong bộ nhớ, quyền/thẻ/decision vẫn đọc mới; bỏ banner refetch làm nhảy trang, tìm user debounce 250ms. Build main JS **605.18 → 400.65 kB**, gzip **181.61 → 127.28 kB**; phần còn lại tải theo trang. Không phát sinh observer request định kỳ sau khi bỏ chip.
- Kiểm chứng: lint/typecheck/build đạt; unit/component **113 passed**. Lượt E2E 74 ca có **73 passed**, một ca chọn nhầm nhãn Chờ duyệt ở bộ lọc khi bảng đã cập nhật; đã thu hẹp locator về bảng và chạy lại toàn bộ nhóm Developer **6 passed**, gồm ca upload/tạo/gửi duyệt đó. Các ca mới về tài khoản cho 3 role, bỏ menu trùng, Admin reset PIN đều đạt trong bộ E2E.
- Kiểm tra web thật 5173: ba tài khoản mở đúng trang Tài khoản; quay lại danh sách user trong cache có **0 request bổ sung**; không còn chip/observer và mục kỹ thuật. Select đầu đọc/nút kết nối thẳng đáy; frame ban đầu **298px**, không có vùng trống lớn. Báo cáo `.runtime/account-navigation-live.json`; ảnh `.runtime/pin-recovery-live-layout.png`. Web/BE/Oracle bridge được giữ chạy để người dùng thử.
- Không đổi Android, labs hoặc push Git trong đợt này.
## 2026-12-14 — Bố cục chi tiết yêu cầu và các tab bằng chứng

- Bổ sung: Đổi mật khẩu dùng container flex căn giữa theo cả hai chiều trong phần màn hình dưới thanh đầu trang; tiêu đề căn giữa, form giới hạn `max-w-xl` và co theo mobile. Nội dung cao hơn màn hình vẫn cuộn tự nhiên, không đặt chiều cao cố định. Không đổi xử lý mật khẩu hoặc API. Có kiểm tra tọa độ tâm tiêu đề/form so với vùng nội dung trong bộ E2E responsive. Web thật 5173 đã phục vụ bản mới (xác minh trực tiếp source Vite). Kiểm chứng lần này: lint/typecheck/build, 113 unit/component và 8 ca responsive E2E ở 390–1440px, zoom 100%/200% đều đạt; kiểm tra tọa độ xác nhận tiêu đề/form nằm giữa.

### Web

- Bỏ khối tóm tắt đầu trang (nhãn Phát hành, package/phiên bản, trạng thái, người tạo, thiết bị) và tiến trình 5 bước theo yêu cầu. Giữ các tab, thông tin APK/đích triển khai trong Tổng quan và toàn bộ thao tác nghiệp vụ.
- So sánh APK / Kiểm chứng dùng chung bố cục: tiêu đề và tải lại cùng hàng; khối hoạt động căn đỉnh với nội dung thay vì tiêu đề. Từ 1440px có cột hoạt động riêng; màn hình hẹp xếp phía dưới, không ẩn mất lịch sử. Hai thẻ APK cân chiều cao, tách thông tin phiên bản/dung lượng và mã định danh/hash; kết quả kiểm chứng chia ô với nhãn Đạt/Không đạt riêng.
- Thêm kiểm thử vị trí thực tế ở 1536/1280/390px, kiểm tra tải lại, hai thẻ cân hàng và không tràn ngang. Điều chỉnh ca gửi/rút/rollback để đối chiếu trạng thái API hoặc thao tác hợp lệ thay vì tìm nhãn thuộc khối đã bỏ.
- Kiểm chứng: lint, typecheck, build và 113/113 unit/component đạt. Responsive/accessibility 15/15, extended 8/8, bố cục mới 3/3 đạt. Chạy lại Developer/handoff 12/12 đạt, gồm tạo/gửi/rút yêu cầu, chống tự duyệt, ký/triển khai và rollback; ba ca cũ tìm nhãn đã xóa được chuyển sang kiểm tra trạng thái trả từ API/thao tác hợp lệ. Web thật 5173 trả HTTP 200.

### Backend / applet / Android

- Không thay đổi trong đợt chỉnh giao diện này. Chưa đổi bảng màu; đọc cấu hình app cho biết teal #0F766E, nhưng không xác nhận giao diện APK đang cài vì ADB không thấy Emulator kết nối.

## 2026-12-14 — Giữ kết nối thẻ và rút gọn Đổi PIN

### Bridge / backend

- Tách vòng đời đầu đọc khỏi xác thực PIN ở `releasepass/bridge.py`. Native console bật giữ kết nối theo digest phiên; hết TTL/kết thúc nghiệp vụ xóa xác thực bằng APDU LOGOUT, giữ handle PC/SC. Ngắt chủ động, logout, shutdown hoặc đổi ảnh thẻ giải phóng handle. Kết nối lại cùng đầu đọc/cùng phiên tái sử dụng handle; phiên khác vẫn bị READER_BUSY.
- Khung thao tác không release đầu đọc khi unmount/chuyển tab. Thêm khung session tồn tại cùng Workspace và các endpoint loopback nội bộ để đọc trạng thái/giải phóng đúng chủ phiên. Không lưu token/PIN ở trình duyệt ngoài bộ nhớ, không đưa PIN vào React/backend. Không đổi applet, CAP, cấu trúc DB hay ảnh NVM.
- Rút gọn khung change-pin; tự dùng kết nối có sẵn, bắt buộc Card ID khớp. Thiếu kết nối hoặc sai thẻ báo tiếng Việt và khóa form. Đổi PIN kết thúc quyền xác thực cũ nhưng giữ kết nối.
- Kiểm chứng: ruff toàn backend/tools và mypy 75 file đạt; 21 ca hồi quy native/console đạt (có 3 ca vòng đời mới, gồm browser thật và Oracle riêng); 3 ca bridge cũ đạt. Browser Oracle được chạy lại riêng sau khi bỏ file public tạm, đạt và không gây hot reload web người dùng.

### Web

- Connection provider nằm ngoài Outlet, giữ thông tin thẻ khi chuyển trang/dự án và xóa khi kết thúc login. Thêm Ngắt kết nối ngay trong Thẻ của tôi; kết quả phản ánh từ bridge, không tự báo ngắt thành công trước phản hồi. Không khôi phục chip Dịch vụ thẻ.
- Đổi PIN tự mở form gọn, bỏ nút đóng bảng và các mục chọn đầu đọc/kết nối/ngắt/log. Sau đổi PIN không bắt kết nối lại.
- Lint/typecheck/build, 115 unit/component và 24 E2E đạt, gồm điều hướng, đổi PIN, chủ động ngắt, đổi tài khoản, ký/triển khai và responsive/zoom.
- Web thật 5173 + Oracle Windows PC/SC 8766 đã kiểm chứng kết nối → PIN/tài khoản → quay lại vẫn cùng Card ID → ngắt chủ động → kết nối lại → logout giải phóng đầu đọc. Không nhập PIN hay sửa thẻ demo. Thẻ đang trong đầu đọc không thuộc tài khoản approver demo nên form PIN được chặn đúng, không tự đổi ảnh thẻ để vượt kiểm chủ thẻ.
- Bridge đã khởi động lại bằng cơ chế dừng mềm; giữ ảnh thẻ, web/backend và dữ liệu cũ. Toàn bộ suite backend đạt **289 passed, 18 skipped** (nhóm Oracle cần opt-in đã chạy riêng ở trên). Không còn ca kiểm thử lỗi chưa xử lý. Các ca đọc trang/provider liên quan được chạy lại sau chỉnh nút kết nối cuối cùng: 31/31 đạt.

## UI tạo tài khoản tối giản, dọn chữ và thử tài khoản/thẻ mới

### Web

- Theo ảnh đã chốt, thay drawer tạo tài khoản bằng modal 512px giữa màn hình, co trên mobile; chỉ ba trường đăng nhập/mật khẩu/xác nhận và hai nút Hủy/Tạo. Nút mắt nằm trong ô, không trùng nút hiện mật khẩu mặc định Edge. Giữ focus trap/Escape/trả focus, chặn đóng khi đang gửi và hiển thị lỗi đúng trường. Thành công mới hiện gán dự án; không có quyền được gán ngầm.
- Rà các trang của cả ba vai trò, bỏ phần mô tả dư ở thẻ/PIN/hồ sơ, tài khoản/khôi phục, cấp thẻ, danh sách và lịch sử, audit/chẩn đoán, kiểm chứng chữ ký và triển khai. Giữ nguyên dữ liệu và nghiệp vụ. Bỏ cả các đoạn giải thích dài tại form đổi PIN/xóa tài khoản/triển khai theo yêu cầu; vẫn giữ thao tác xác nhận, nhập tên tài khoản khi xóa, nhãn trường và thông báo kết quả.
- Sửa trạng thái login khi cập nhật nóng: token/hạn phiên giữ trong bộ nhớ HMR, AuthProvider có thể khôi phục khi remount. Browser thật đã hot-update AccountPage và AuthProvider, kiểm marker document/route/tên tài khoản không đổi; localStorage/sessionStorage vẫn rỗng. Giới hạn: F5/full reload vẫn mất phiên; đây không phải refresh token/cookie login.
- Lint/typecheck/build đạt; **119 unit/component đạt**, gồm xác nhận mật khẩu, phản hồi trường bị trùng, xóa dữ liệu mật khẩu khi gửi, khôi phục login chưa hết hạn và xóa khi logout. Chạy toàn bộ **80 E2E**: 79 đạt, một ca CSV còn tìm câu hướng dẫn đã xóa; cập nhật sang kiểm nút Tải CSV và chạy lại ca đó đạt, gồm xác thực Bearer/hash APK/nội dung CSV. Modal desktop/mobile, tạo/gán quyền/cấp thẻ, PIN, ký/triển khai/rollback, responsive và bảo mật phân quyền đều đạt; không còn ca lỗi chưa xử lý.

### Kiểm thử với web/backend/Oracle thật

- Đã tạo `approver_test_b53ddd`, gán Approver tại ReleasePass Demo. Cấp thẻ Oracle riêng: Card ID `6b58720b-10fb-4643-8d84-3fef09e3abf0`, slot `24aa4857-8b0a-483b-80ee-b13e707fa0ce` tên `Thẻ thử · approver_test_b53ddd`.
- Đăng nhập tài khoản mới trên web 5173: chỉ thấy thẻ riêng; kết nối Oracle Windows PC/SC, nhập PIN mới và xác thực thành công, đọc hồ sơ mã hóa từ thẻ khớp dữ liệu đã cấp. Chuyển trang vẫn giữ kết nối, logout giải phóng. Đã đối chiếu tài khoản approver demo giữ Card ID cũ và trả đầu đọc về slot ban đầu `8025491e-f52c-42a4-9a30-24025f6bd36d`.
- Thông tin truy cập thử nằm trong `.runtime/NEW_APPROVER_TEST_ACCESS.json`, gitignored; báo cáo không chứa mật khẩu/PIN trong `.runtime/new-approver-test-report.json`, ảnh thật `.runtime/create-account-live.png` và `.runtime/new-approver-card-live.png`. Không đưa bí mật vào mã nguồn/test/audit/chat.
- Một ảnh trống dư phát sinh khi kiểm thứ tự chuẩn bị phiên cấp được xác minh chưa cá nhân hóa rồi chuyển sang `D:\JavaCard\build\test-artifacts\unused-oracle-card\30717919-8136-4f9b-8066-a982f895c7f4`; giữ file phục hồi và backup catalog, bỏ mục dư khỏi danh sách chọn. Không xóa hay đổi các thẻ người dùng.
- Không thay backend API, database schema hoặc applet trong đợt này; chỉ tạo dữ liệu demo đã được yêu cầu để chứng minh mỗi tài khoản có thẻ Oracle riêng.


## Card ID serial và luồng ký từng bước — 15/12/2026

### Backend và Oracle

- Migration 0019 thêm bộ đếm theo năm; backend tự cấp Card ID thật `RP-2026A-0001`, hết 9999 chuyển lô B, sang năm bắt đầu A. Enrollment đã lưu không tái sử dụng số. UPSERT chống trùng khi cấp đồng thời. Giữ nguyên ID các thẻ UUID cũ, không nạp lại hay đổi PIN thẻ demo. Xem CARD_SERIALS.md.
- Cập nhật cả hai thư viện wire, ticket/receipt/descriptor/PIN recovery và bridge/form/công cụ thẻ để hỗ trợ serial 13 ASCII + 3 NUL trong identity 16 byte. UUID của user/request/slot và ngẫu nhiên của khóa/nonce không đổi.
- Full backend: 313 passed / 18 skipped; 6 ca kiểm thử riêng kiểm tra allocator/PIN/frame đạt; 7 ca native Oracle (CAP card-recovery, ảnh NVM tạm) đạt gồm cấp, ký, quota, hồ sơ/ảnh, đổi/khôi phục PIN, thay khóa, restart; root applet/wire: 28 ca đạt. Ruff/mypy đạt.
- Sao lưu mã hóa DB+NVM đã kiểm tra restore, bản `rpstack-20261215T213425-56ee3ca4.rpsys` trên D/E trước cập nhật. Schema đang chạy 0019, 16 thẻ cũ giữ nguyên, counter chưa cấp số production; backend/bridge health OK. Không tạo tài khoản/thẻ test trong DB demo.

### Web

- Mocks cấp serial mới, chấp nhận cả serial/UUID cho ký và hủy duyệt; OpenAPI mô tả Card ID mới, đã xuất và sinh type lại.
- Trang ký chuyển thành 4 bước: so sánh → nội dung ký → PIN/ký → kết quả. Chỉ một bước xuất hiện, có Tiếp tục/Quay lại; quay về so sánh bỏ xác nhận/challenge cũ; dữ liệu thay đổi/hết hạn vẫn buộc xác nhận lại. Kết quả chỉ xuất hiện sau đối chiếu với backend. Giữ nguyên quyền/revision/hash/expiry/sai chủ thẻ.
- Bỏ tên dự án lặp, mã bản nền kỹ thuật, dòng Thay đổi lặp và nhắc chủ thẻ; quyền Android chỉ hiện khi có thêm/bỏ. Giữ nhãn, dữ liệu APK và cảnh báo cần xử lý.

- Kết quả web cuối: lint/typecheck/build đạt; 130 unit/component đạt, ca SigningPage chạy lại sau dọn chữ đạt. E2E admin/handoff/wizard: 15 ca đạt ngay, một ca cấp serial tìm ra mock personal-operations còn ép UUID; đã sửa theo từng flow, chạy lại ca cấp → nhận diện chủ thẻ mới → hồ sơ/ảnh → đổi PIN đạt. Hai ca wizard desktop/mobile và 6 ca ký/triển khai/sai thẻ/hết hạn đạt. Bốn ca tạo tài khoản/khôi phục/kết nối đạt.
- Kiểm tra thêm 3 ca native lifecycle trên serial đạt: giữ kết nối qua thao tác, F5 và hết phiên PIN; ngắt/logout chỉ giải phóng đúng đầu đọc của phiên. Web5173/backend8001/bridge8766 và form serial connect/change-pin đều trả200.
- Ghi nhận góp ý mới: so sánh chi tiết vẫn lặp giữa tab so sánh và bước đầu ký; đã đề xuất giữ bảng đầy đủ ở tab, dùng bản tóm tắt/link chi tiết trong luồng ký. Chưa thay cấu trúc phần này khi mới đang trao đổi ý kiến.


## Áp dụng mẫu màn ký và căn lại từ chối — 15/12/2026

### Web

- Áp dụng ảnh đã được người dùng duyệt: bỏ banner yêu cầu lặp, giữ một thẻ trung tâm với bản đang cài → bản đề nghị, package, các thay đổi chính và liên kết tới tab so sánh chi tiết của đúng yêu cầu. Không lặp bảng hash/ID trong màn ký. Bốn bước chỉ hiện nội dung hiện hành; giữ xác nhận APK, kiểm tra revision/comparison/descriptor, thời hạn và quyền trước khi mở PIN.
- Tóm tắt đọc dữ liệu backend: chứng chỉ khác hiển thị cảnh báo, APK giống không báo thay đổi, lần phát hành đầu không gán trạng thái khớp với bản nền không tồn tại. Quyền thêm/bỏ và cảnh báo chính sách vẫn hiển thị khi có; mã version_code lớn giữ nguyên dạng string.
- Nút Từ chối nằm trong footer cùng hàng với Tiếp tục hoặc Xác nhận; không còn khối rời bên ngoài. Trên mobile nhóm thao tác xuống hàng và căn phải. Hộp lý do giữa màn hình, nền trắng, nút xác nhận đỏ/chữ trắng, hủy/X/Escape, focus vào lý do và trả focus khi đóng; lý do trống hoặc toàn khoảng trắng không gửi; khóa thao tác khi đang gửi. Quyền từ chối/hủy duyệt vẫn do các helper nghiệp vụ cũ quyết định.
- Lint/typecheck/build đạt. 134 unit/component đạt. Toàn bộ 91 E2E: 90 đạt, một ca còn tìm nhãn quay lại cũ; cập nhật nhãn và chạy lại nhóm 10 ca ký/từ chối đạt 10/10, gồm sai thẻ, hết hạn, nhận hạn mức/ký/chuẩn bị/cài, hủy duyệt, quay lại, liên kết so sánh, từ chối trên desktop/mobile.
- Kiểm chứng riêng web thật 5173: dữ liệu phiên bản/chứng chỉ/APK khớp API, nút từ chối thẳng hàng, dialog căn giữa desktop/mobile và liên kết so sánh đúng. Chỉ mở/hủy lý do, không gửi quyết định, không nhập PIN hay thay đổi thẻ demo. Báo cáo `.runtime/signing-summary-live-report.json`, ảnh `.runtime/signing-summary-live.png`, `.runtime/signing-summary-mobile-live.png` và `.runtime/signing-rejection-1440-live.png`.

### Backend và thẻ

- Không đổi API, quyền backend, applet, khóa, PIN, dữ liệu hoặc NVM trong đợt sửa giao diện này.


## Bỏ mục APDU trong khung thao tác — 15/12/2026

- Xóa mục APDU của thao tác khỏi template dùng chung cho cấp thẻ, kết nối, PIN, hồ sơ, ký/hủy duyệt, nhận hạn mức và triển khai. Bỏ cả đoạn JavaScript ghi vào phần đã xóa và CSS liên quan để các form không lỗi khi khởi tạo hoặc nhận phản hồi. Không sửa cơ chế giao tiếp thẻ hoặc trang monitor riêng.
- Kiểm tra syntax JavaScript đạt; 15 test frame/monitor đạt. Chín khung trên bridge đang chạy không còn mục APDU. Form đổi PIN kiểm tra desktop/mobile đạt với toàn bộ API thẻ bị chặn bằng dữ liệu thử, không đổi PIN thật.


## Áp dụng giao diện Nội dung ký và PIN — 15/12/2026

### Web và bridge

- Áp dụng hai ảnh đã duyệt, cùng chiều rộng/thanh bước/màu của màn tóm tắt. Bước Nội dung ký gọn theo ba hàng, dùng metadata thật và hết hạn thực; giữ nguyên kiểm tra descriptor/revision/comparison/card.
- Bước PIN hiển thị thẻ sở hữu đúng, một input 6 chữ số với mắt, ba nút footer thẳng hàng; không lặp nút bên React. PIN vẫn ở iframe. Thêm tín hiệu điều hướng back/reject có kiểm origin/source/flow/op/allowlist; từ chối sử dụng đúng helper phân quyền và mutation hiện có. Hủy dialog không gửi API từ chối.
- PIN sai được hiển thị tiếng Việt theo số lượt thực. Chặn ký khi khóa; xóa input cả khi đang hiện PIN và khi quay lại/từ chối. Sửa Enter trên nút mắt để không kích hoạt ký. Sau kết quả thành công khóa nút, chờ host đối chiếu backend. Khung dùng chung không làm mất bố cục đổi PIN.
- Từ chối từ bước 2 hoặc 3 mở cùng dialog; backend REJECTED mới chuyển màn Kết quả, không để lại iframe ký hoặc nút triển khai.

### Kiểm thử Oracle tách biệt

- Hai ca browser + bridge + Oracle native + PostgreSQL thật dùng NVM tạm: sai PIN hai lần (còn2/còn1), đúng lần tiếp theo tạo đúng một approval, trừ một lượt và trả retries về3; sai ba lần không tạo approval, không trừ hạn mức, khóa vẫn còn sau chạy lại simulator, PIN đúng cũng bị chặn CARD_BLOCKED.
- Kiểm tra PIN không xuất hiện trong postMessage; nút mắt bằng Enter không ký; quay lại/từ chối xóa PIN mà không gọi quyết định ký. Không thử PIN hoặc đổi dữ liệu trên thẻ demo.
- Kiểm tra giao diện React tại5173 với metadata chỉ đọc, chặn toàn bộ tạo challenge/API thẻ: khung PIN native hiển thị, React không có input password, nút từ chối từ iframe mở dialog host, vừa desktop/mobile. Ảnh `.runtime/signing-content-applied.png`, `.runtime/signing-pin-applied-1440.png`, `.runtime/signing-pin-applied-390.png`; báo cáo `.runtime/signing-pin-ui-report.json`. Đây là kiểm tra giao diện có chặn API ghi, tách riêng hai ca Oracle native trên.

- Kết quả cuối: lint/typecheck/build web đạt; 135 unit/component đạt. Toàn web92 E2E có91 đạt ngay, một ca Developer còn tìm trạng thái trên bảng thay vì màn chi tiết; sửa kiểm phản hồi submit=PENDING_APPROVAL và nút Rút yêu cầu, chạy lại cả6 ca Developer đạt. Nhóm wizard mới5/5 đạt sau kiểm tra cuối. Backend toàn bộ314 passed/18 skipped; ruff/mypy đạt; hai ca native Oracle trên chạy riêng đều đạt, gồm thao tác mắt bằng Enter. Test frame/monitor15 đạt; form đổi PIN desktop/mobile đạt.
- Không còn lỗi kiểm thử chưa xử lý trong phạm vi này; không đổi API backend, applet, khóa/PIN hay ảnh thẻ đang demo.


## 15/12/2026 — Áp dụng màn Kết quả ký duyệt

- Áp dụng ảnh mẫu đã duyệt vào bước 4: một thẻ nội dung căn giữa, biểu tượng/trạng thái, package, phiên bản, thiết bị, người ký và thời điểm ký; footer Xem bằng chứng/Chuẩn bị triển khai. Responsive desktop/mobile; không thêm bảng kỹ thuật, PIN hoặc APDU.
- Bản ghi approval không tự chứng minh chữ ký hợp lệ. Màn Kết quả gọi API verification hiện có, đối chiếu descriptor_hash, signature_hex, counter, key_version, request/revision, chủ thẻ và Card ID với lượt ký hiện tại trước khi hiển thị thành công. Lỗi kiểm chứng, kể cả khi còn dữ liệu cache, gỡ trạng thái hợp lệ và nút triển khai; có đọc lại kết quả và mã tra cứu khi API trả lỗi.
- Từ chối chỉ hiển thị sau trạng thái REJECTED từ backend; không hiển thị người ký/thời điểm ký giả và không đánh dấu các bước ký trước đó đã hoàn tất. Có nút trở về hàng chờ. Hủy lượt duyệt vẫn giữ tại Chi tiết yêu cầu theo quyền hiện có.
- Chữ ký hợp lệ và khả năng triển khai là hai kết quả riêng. Duyệt thiếu người, dữ liệu không khớp, thẻ/PIN/khóa/quyền mất hiệu lực, approval bị hủy/hết hạn/đã dùng, dự án khóa, thiết bị bận/mất runner hoặc lỗi tải đều chặn nút Chuẩn bị triển khai. Nhóm duyệt dùng group ID, lượt duyệt đơn dùng approval ID. Không hiển thị đã cài APK từ kết quả ký.
- Không thay đổi API, applet, khóa/PIN, dữ liệu hoặc ảnh thẻ demo. Ca Oracle dùng database và NVM riêng.

- Kiểm tra cuối: lint, TypeScript và build web đạt; 171 unit/component đạt. 21 E2E ký/duyệt/triển khai/từ chối/quorum/thu hồi/đổi PIN trên mock đạt, desktop 1440px và mobile 390px không tràn ngang. Oracle native 2/2 đạt trên NVM/database riêng: sai PIN hai lần rồi ký đúng chỉ tạo một approval, và sai ba lần khóa bền vững, không tạo approval/không trừ hạn mức.
- Ảnh giao diện thực thi từ E2E: `web/test-results/signing-result-1440.png`, `signing-result-390.png`, `signing-result-rejected.png`, `signing-result-quorum-blocked.png`. Đây là ảnh với dữ liệu mock, không phải giao dịch ghi lên thẻ demo. Web thật 5173 trả HTTP 200 và đang phục vụ component Kết quả mới.
- Sau rà soát cuối, chặn thêm trạng thái request.approval_round_invalidated, approval.effective=false, nhóm sai request và nhóm không APPROVED ngay cả khi verification cache vẫn can_deploy=true; bốn ca hồi quy tương ứng đạt.
- Kiểm lại sau các điều kiện chặn cuối: cả 4 E2E chọn lọc đều đạt (quorum hai người, ký → chuẩn bị → triển khai và màn Kết quả desktop/mobile). Log `.runtime/signing-result-guards-e2e.log`; các kiểm tra trước đó ở `.runtime/signing-result-*-final.log`, Oracle ở `.runtime/signing-result-native.log`.


## Thẻ Developer và nhiều cổng giả lập Oracle

### Backend/bridge
- Mở enrollment và thao tác thẻ cá nhân cho Developer; giữ quyền duyệt, triển khai và nhận hạn mức ở Approver. Có thẻ không làm phát sinh membership.
- Thêm RuntimePool: NVM/khóa/transport/lock/cổng SDK riêng từng thẻ mới, định tuyến theo phiên; giữ thẻ ban đầu trên PC/SC. Không thay các Card ID cũ; serial mới tiếp tục tăng bằng bộ đếm PostgreSQL.
- Test native dùng tài khoản mới, DB/schema riêng, hai NVM tạm; cấp thẻ, PIN, cổng khác nhau, đúng chủ, từ chối nhầm thẻ/quyền, đổi PIN, restart giữ dữ liệu và nhập sai ba lần không ảnh hưởng thẻ kia.

### Web
- Developer có Thẻ của tôi/Hồ sơ/PIN & bảo mật/Biên nhận, hình thẻ tông indigo và nhãn role. Hạn mức ký và Chờ duyệt vẫn riêng Approver; Admin chọn được cả hai loại chủ thẻ khi cấp.
- E2E Developer đổi PIN và F5; E2E kết nối Approver qua tab/route/logout đạt. Không đưa PIN vào React hoặc API backend.


### Kết quả nghiệm thu bổ sung
- Backend toàn bộ: 313 passed, 21 skipped (các ca native opt-in chạy riêng); nhóm quota sau thay đổi cuối: 26 passed. Ruff/mypy đạt.
- Web: 171 unit/component passed; lint/typecheck/build đạt. E2E Admin + Developer: 9 passed; thêm E2E kết nối Approver qua route/logout đã đạt. Chạy lại Developer sau chỉnh serial: 1 passed, ảnh `.runtime/developer-card-ui.png`.
- Native Oracle: nhóm đa thẻ + khôi phục PIN gốc 3 passed; ca đa thẻ cuối chạy lại 1 passed gồm tài khoản Developer mới, 8 lần đọc hồ sơ song song, serial RP-2026A-0002 → 0003, port test 51492/51499, restart giữ PIN/hồ sơ, khóa PIN riêng, chặn nhận/cấp hạn mức Developer, Admin khôi phục PIN trên đúng VM mà Approver vẫn kết nối. Đây là các serial/port trong môi trường test đã dọn, không phải dữ liệu demo thật. Log `.runtime/developer-oracle-native-final.log`.
- Đã nạp lại backend8001/bridge8766; web5173 vẫn chạy. HTTP health cả ba200. Không sửa NVM/PIN/tài khoản demo, không dừng JCIDE/labs.


## Tái kiểm tra Developer và Approver kết nối đồng thời

- Bổ sung kiểm tra mở hai kết nối bằng hai worker đồng thời, đối chiếu `/me/cards` mỗi tài khoản có đúng một thẻ ACTIVE, hai NVM và hai process Oracle thật khác nhau.
- Đọc hồ sơ APDU song song 8 lượt; ngắt Developer rồi đọc tiếp thẻ Approver, kết nối lại và làm ngược lại. Cả hai chiều đều giữ được phiên thẻ còn lại, không cần nhập PIN lại cho bên còn kết nối.
- Kết quả: 1 native integration test passed trong22,88 giây, Ruff đạt. Hai Card ID test RP-2026A-0002/0003, hai cổng55802/55809. Log `.runtime/two-accounts-oracle-concurrency.log`; các tài khoản/NVM test được dọn theo fixture, không dùng dữ liệu demo thật. Không sửa mã production cho lần kiểm tra này.


## Cấp cổng giả lập tuần tự từ19001

### Bridge và kiểm thử
- Thay chọn cổng ngẫu nhiên bằng bộ cấp19001 tăng dần, lưu cổng theo slot và mốc cuối trong catalog; tránh cổng đã cấp, phát hiện cổng đang listen thật, không tái dùng số thấp khi restart. Có chuyển metadata legacy, kiểm tra hết dải, giữ định danh/NVM.
- Kiểm tra20 ca đạt: bộ cấp cổng, tái đọc catalog, idempotency, bỏ qua cổng bận,8 tạo thẻ đồng thời không trùng, listener thật, Oracle hai role đồng thời và vòng đời kết nối/trình duyệt. Native dùng19001/19002,2 VM riêng,8 đọc song song, ngắt độc lập cả hai chiều; log `.runtime/sequential-oracle-ports-tests.log`. Ruff đạt.
- Đã nạp bridge thật và chuyển13 slot đã lưu sang19001–19013, mốc cuối19013. So sánh SHA-256 trước/sau:13 ảnh NVM không đổi; catalog cũ sao lưu ở `.runtime/catalog.before-sequential-ports.json`. Báo cáo `.runtime/sequential-ports-migration.json`. Thẻ gốcPC/SC vẫn9025, không dừng JCIDE/labs.

### Web
- Không đổi giao diện hay API frontend; web5173 và bridge8766 giữ nguyên. Người dùng kết nối đúng thẻ theo tài khoản, không phải tự chọn cổng.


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


### Kết quả cuối đợt PIN lần đầu

- Backend: **321 passed, 23 skipped** (native/environment opt-in chạy riêng), 567.45s; ruff và mypy đạt.
- Native Oracle chạy riêng: kích hoạt/khóa/khôi phục trước lần đầu/restart **1 passed**; recovery hồ sơ/ảnh/hạn mức/biên nhận **2 passed**; Developer/Approver đồng thời cùng luồng kích hoạt **1 passed**.
- Web: **172 passed**, lint/typecheck/build đạt. Edge frame thật ở 1440/390 px: xác nhận PIN, default cục bộ, xóa input đạt; toàn bộ API thẻ bị intercept ở bài UI này.
- Migration 0020 đã áp dụng; web5173/backend8001/bridge8766 trả200. Xác nhận approver/tutu vẫn có card_activation_required=false. Không có replacement hay thu hồi thẻ cũ được chạy.
- Hướng dẫn: FIRST_USE_PIN.md. Mô hình KEK mới chỉ cho ảnh cấp mới; thẻ cũ giữ CAP/NVM theo quyết định cuối.


## Khôi phục PIN do chủ thẻ hoàn tất — 21/12/2026

**Backend/applet:** thẻ mới dùng CAP owner-recovery (key model4, recovery mode2). S riêng từng thẻ mã hóa ở backend, RSA-OAEP-SHA256 vận chuyển tới thẻ với public key có chứng thực ECDSA; HKDF tạo R bọc K. KEK vẫn chỉ PIN+salt/PBKDF2, giữ K và ciphertext khi reset. Cập nhật nguyên tử PIN/envelope/counter và hai pha S hiện tại/đang chuyển. Một yêu cầu mở/thẻ, Admin không tự duyệt và không thực thi bước đặt PIN mới; chủ thẻ là người thực hiện. Giữ API legacy tách biệt và chặn Admin reset trực tiếp trên thẻ custody mới. Thẻ cũ không thay đổi CAP/NVM/khóa/PIN.

**Web:** Thẻ của tôi → PIN & bảo mật → Quên PIN / Mở khóa thẻ. Admin vào Quản lý thẻ → Khôi phục PIN chỉ có Duyệt/Từ chối/Gia hạn. PIN mới nhập hai lần trong frame cục bộ của chủ thẻ; không có PIN tạm. Thông báo dẫn tới đúng mục; danh sách 10 mục/trang. Nhãn hiệu lực thẻ tách trạng thái kết nối Oracle.

Chi tiết, API và hướng dẫn: [OWNER_PIN_RECOVERY.md](OWNER_PIN_RECOVERY.md).


### Nghiệm thu owner recovery

- CAP owner-recovery build thành công, converter 0 lỗi/0 cảnh báo. Dùng chung SHA engine theo từng thao tác để không vượt giới hạn tài nguyên Oracle khi archive; hồi quy profile/photo/quota/sign/archive/rotation đã đạt.
- Backend toàn bộ: **324 passed, 25 skipped** (native opt-in riêng). Nhóm quyền/đồng thời/gia hạn/legacy sau chỉnh sửa cuối: **5 passed**. Ruff/mypy đạt; hợp đồng API đã xuất và types web đã sinh lại.
- Oracle model4: **9 passed** gồm owner recovery, mất ACK/restart/rotate S lần hai, 5 nghiệp vụ Oracle cơ sở, 2 role/port và khóa trước kích hoạt đầu. CAP cuối sau dọn mã cũ: **4 passed** cho các luồng nhạy cảm chính. CAP legacy thử nghiệm: **2 passed** tương thích.
- Web: **174 passed**, lint/typecheck/build đạt; E2E Edge **4 passed** với Admin chỉ duyệt, chủ thẻ tự đặt PIN; frame thật desktop1440/mobile390 không có PIN trong postMessage về React.
- Migration0021 đã áp dụng. Backup mã hóa cuối đã restore_verified,1210 files, có counts các bảng custody/request/notifications; lưu D và E. Các dữ liệu test đều ở schema/NVM riêng; dữ liệu demo vẫn17users/16cards, không tạo tài khoản test mới trên DB demo.
- Đối chiếu **14 CAP legacy không đổi**, **2 thẻ cũ vẫn ACTIVE và không có RecoverySecret mới**. Không migrate/cấp lại/reset các thẻ cũ. Web5173/backend8001/bridge8766 đều200 sau khởi động lại.
- Đã đổi nhãn thông tin thẻ thành Hiệu lực thẻ/Còn hiệu lực, độc lập trạng thái kết nối.


## Gỡ tab biên nhận và kiểm tra kết nối approver

Web: bỏ tab Biên nhận thẻ trong Thẻ của tôi; các URL cũ `/my-receipts` và `/my-card/receipts` chuyển về Thẻ của tôi. Cơ chế lưu/kiểm chứng/archival biên nhận phía backend và thẻ được giữ nguyên. Typecheck/lint/build và 174 unit test đạt.

Runtime/backend: phát hiện backend thực tế là tiến trình con của pythonw launcher, registry trước đây ghi PID launcher. Lệnh khởi động nay nhận diện và lưu PID thật đang nghe đúng cổng, không tạo trùng; thêm `-RestartBackend` để chủ động nạp bản mã mới. Đã nạp lại backend đang phục vụ, kiểm tra gọi lệnh bật lần nữa tái dùng đúng PID. Không thay PIN, Card ID hay NVM của approver.

Kiểm tra Edge trên web thật: đăng nhập approver bằng thông tin demo đã lưu, xác nhận tab đã gỡ, bấm Kết nối thẻ trả200 và giao diện hiện Đã nhận diện thẻ của bạn. Không nhập PIN; phiên kiểm tra đã đăng xuất và nhả đầu đọc, không đăng xuất phiên trình duyệt của người dùng.

## Bỏ phụ thuộc DPAPI cho khóa persistence backend

Backend: `AUDIT_KEY_FILE` đọc khóa hex từ file bí mật riêng, tương thích cùng khóa môi trường `AUDIT_KEY`; không còn dùng Windows API. Từ chối file lỗi/thiếu/quyền POSIX quá rộng, không tạo khóa mới tự động. Công cụ chuyển đổi một lần đã giữ nguyên khóa hiện tại, ghi file ACL riêng và đổi `.env`; DB/thẻ/PIN không sửa. Nạp lại backend và các healthcheck đạt. Không khẳng định toàn bộ Oracle/backup/script Windows đã chuyển nền tảng.

Kiểm tra riêng: 8 test khóa đạt, 1 kiểm tra quyền POSIX bỏ qua trên Windows; ruff toàn backend và mypy 85 file đạt; OpenAPI đã xuất. Hai test Oracle native đạt: khóa 3 PIN sai, chủ thẻ tự khôi phục, bảo toàn dữ liệu/restart và đối soát mất phản hồi/S xoay vòng. Dùng NVM/schema test riêng. Web thật: approver đăng nhập/kết nối200, không nhập PIN, không sửa thẻ cũ. Web: không đổi giao diện/API trong đợt này.

Backup cuối AES-256-GCM đã phục hồi thử và đối chiếu bản sao D/E: 1214 file, users17/cards16; file khóa mới có trong archive mã hóa và đối chiếu bằng đúng khóa đang chạy. Khóa backup Windows là phần riêng, vẫn dùng cơ chế cũ. Hướng dẫn triển khai: `docs/PERSISTENCE_KEY.md`.

## Rút gọn điều hướng Admin

Web: bỏ Lịch sử, Giám sát triển khai, Chẩn đoán và Cấu hình triển khai khỏi menu Admin. Nhóm Tra cứu rỗng tự ẩn. Developer/Approver giữ điều hướng nghiệp vụ hiện có; Admin được gán role dự án rõ ràng vẫn giữ thao tác của role đó. Đường dẫn nội bộ/API và quyền backend không đổi.

Thanh trên: ẩn bộ chọn dự án/tên demo ở không gian quản trị, tổng quan/tài khoản Admin và tài khoản Admin không có membership nghiệp vụ. Giữ chuông thông báo, tài khoản và nhãn Admin; không hiện banner khóa của dự án mặc định ở trang quản trị toàn hệ thống. Quản lý dự án/thành viên vẫn trong mục riêng; vào chi tiết dự án thì chọn đúng dự án bằng URL.

Backend: không đổi quyền/API cho yêu cầu rút gọn menu này. Đã cập nhật snapshot menu và kiểm tra giao diện desktop/mobile; các test nghiệp vụ cũ truy cập đường dẫn triển khai nội bộ thay vì phụ thuộc menu đã gỡ.

Kết quả cuối: backend **333 passed, 26 skipped** (native opt-in/quyền POSIX kiểm tra riêng), ruff/mypy/OpenAPI đạt; thêm **2 native Oracle** khôi phục đạt. Web **174 test**, lint/typecheck/build đạt; **5 E2E** liên quan đạt (2 điều hướng desktop/mobile, quorum, Admin thu hồi/đối soát, đăng ký/gán runner). Một test E2E ban đầu còn bấm menu Lịch sử đã gỡ; đã sửa sang URL nội bộ và chạy lại đạt. Trên web thật: Admin đăng nhập, bốn menu vắng mặt, header không có bộ chọn dự án, trang quản lý dự án vẫn mở; đăng xuất chỉ phiên test.

## Màu trạng thái thống nhất cho ba vai trò

Web: dùng chung StatusBadge dạng pill nền nhạt, viền cùng tông, chữ đậm và icon. Thành công/hoạt động/đã nhận xanh emerald; chờ duyệt/chờ nhận/sắp hết hạn vàng amber; đang xử lý/đang triển khai/chờ đối soát xanh dương; lỗi/hết hạn/thu hồi/khóa đỏ rose; nháp/đã hủy/vô hiệu hóa/lưu trữ xám slate. Trạng thái chưa biết giữ nguyên nhãn và dùng màu trung tính, không suy ra thành công.

Đã rà Admin/Developer/Approver: bảng Người dùng và chi tiết tài khoản, khoản cấp hạn mức ở cả Admin và chủ thẻ, APK đang dùng/lưu trữ, kết nối thẻ, hiệu lực thẻ/PIN/khóa, khôi phục PIN, phiên sửa hồ sơ, đồng bộ thu hồi, runner và khóa phát hành. Các bảng yêu cầu/triển khai/lịch sử dùng chung tự nhận màu mới. Giữ nguyên nhãn nghiệp vụ, bộ lọc và quyền; cập nhật hồ sơ vẫn có vùng đọc thông báo cho trình đọc màn hình. Không ép màu vào option của select hệ điều hành.

Kiểm tra: lint/typecheck/build và **174 unit** đạt; **18 E2E** đạt, có kiểm tra nền màu thực của khoản cấp trước/sau hủy và trạng thái tài khoản sau vô hiệu hóa/kích hoạt. Kiểm tra web thật bằng phiên Admin riêng: Người dùng có ACTIVE/DISABLED, Cấp hạn mức có ACCEPTED/EXPIRED, Quản lý thẻ có ACTIVE/REVOKED/VALID; các nhãn có nền/chữ/viền màu thực tế. Không sửa dữ liệu nghiệp vụ của người dùng. Backend: không thay đổi trong đợt này.

## Thiết kế lại danh sách Người dùng

**Web:** bố cục gọn gồm tìm kiếm, lọc vai trò/trạng thái, avatar, tên tài khoản mở chi tiết và menu ⋯ quản lý từng dòng. Bỏ biểu tượng con mắt; căn giữa cả tiêu đề và nội dung toàn bộ cột, kể cả vai trò, số dự án, trạng thái và nút thao tác. Phân trang 10 tài khoản, không hiển thị tổng số giả. Vai trò và số dự án lấy từ dữ liệu thật; không tạo họ tên giả khi API chỉ trả username.

Menu dùng lại quyền và API hiện có cho phân quyền, đặt lại mật khẩu, vô hiệu hóa/kích hoạt và xóa có xác nhận tên tài khoản/lý do. Không cho tự xóa/vô hiệu hóa tài khoản đang đăng nhập; tài khoản đã xóa vẫn giữ lịch sử. Dialog chặn đóng trong lúc đang gửi. Menu hỗ trợ bàn phím, trả focus và tự điều chỉnh vị trí khi cuộn trên điện thoại.

**Backend:** không thay đổi schema, quyền hoặc API. API danh sách chưa có bộ lọc vai trò/tổng số; bộ lọc vai trò hiện đọc theo lô và dùng cache chi tiết để lọc đúng cả tài khoản vô hiệu hóa trên các trang sau. Với tập dữ liệu lớn, nên bổ sung bộ lọc vai trò theo lô ở server trong một đợt backend riêng. Danh sách mặc định vẫn chỉ tải trang hiện tại.

**Kiểm tra:** lint/typecheck/build đạt, **176 unit / 30 file** đạt; **16 E2E** liên quan đạt trên Edge, gồm desktop/mobile, tạo tài khoản, phân quyền, lọc, reset mật khẩu, vô hiệu hóa/kích hoạt, xóa/hủy và phân trang. Có hồi quy bộ lọc tìm người dùng sau 100 bản ghi và hủy bộ lọc cũ không làm hỏng yêu cầu mới. Các thao tác thay đổi tài khoản chạy trên dữ liệu mock riêng. Web thật kiểm tra chỉ đọc: toàn bộ th/td căn giữa, menu mở được, bấm tên mở đúng chi tiết; đăng xuất riêng phiên kiểm tra, không sửa tài khoản/thẻ demo.

### Căn giữa hộp thoại xóa tài khoản và đặt lại mật khẩu

Web: hai thao tác từ danh sách Người dùng và trang chi tiết dùng Modal giữa màn hình thay Drawer cao toàn màn hình. Khung tự co theo nội dung, nút đóng góc phải, nút Hủy/Xác nhận ở cuối; màu đỏ dành cho xóa. Giữ xác nhận đúng username, lý do, kiểm tra mật khẩu và chặn đóng trong lúc gửi. Focus ban đầu ở Hủy để tránh thao tác phá hủy ngoài ý muốn. Backend/API không đổi.

Kiểm tra hồi quy: kiểm tra vị trí giữa ngang/dọc trên desktop1440/mobile390, hủy không sửa tài khoản; luồng phân quyền/reset mật khẩu/vô hiệu hóa/kích hoạt/xóa và thu hồi phiên giữ lịch sử trên dữ liệu mock riêng.

Lint/typecheck/build và **176 unit / 30 file** đạt. Bốn bài E2E giao diện/vòng đời tài khoản đều đã báo đạt; dữ liệu demo không bị thay đổi.

### Rút gọn màn Phân quyền dự án từ Người dùng

Web: khi vào `?assign=1`, chỉ giữ tên tài khoản, vai trò theo dự án và form gán vai trò. Ẩn liên kết Về danh sách người dùng, badge tài khoản/thẻ, Trạng thái tài khoản và Bảo mật/vòng đời tài khoản. Trang chi tiết mở bằng tên tài khoản vẫn giữ các thao tác quản lý; menu ⋯ vẫn cho reset mật khẩu/xóa trực tiếp. Không đổi quyền hoặc API backend.

Kiểm tra: lint/typecheck/build và **176 unit** đạt. E2E kiểm tra màn phân quyền không còn các khối dư, gán Developer/Approver thành công rồi trở lại danh sách bằng điều hướng chính; hồi quy quản lý tài khoản đi qua trang chi tiết riêng.

Kết quả E2E cuối: **12 passed**, gồm vòng đời tài khoản, phân quyền, hộp thoại desktop/mobile và các hồi quy Admin. Toàn bộ thao tác ghi chạy trên mock, không sửa tài khoản/thẻ demo.

### Đăng xuất ở cuối thanh bên

Web: bỏ dropdown Tài khoản ở header, đặt nút chữ Đăng xuất ở cuối thanh bên trái cho cả ba vai trò. Thanh bên desktop cố định theo chiều cao màn hình, phần điều hướng cuộn riêng; trên điện thoại nút nằm cuối menu điều hướng. Giữ mục Tài khoản trong menu cho thông tin cá nhân/đổi mật khẩu. Dùng lại luồng logout hiện có để kết thúc phiên và giải phóng kết nối thẻ, không đổi cơ chế xác thực/backend. Cập nhật các E2E cũ dùng dropdown sang thao tác mới, hỗ trợ mở menu khi màn hình nhỏ.

Ảnh thiết kế Phân quyền dự án mới chỉ là bản xem trước theo yêu cầu; chưa áp dụng bố cục ảnh vào mã nguồn.

Lint/typecheck/build và **176 unit** đạt. Kiểm tra trình duyệt gồm vị trí nút ở cuối thanh bên, không có icon/dropdown header, đăng xuất xong reload không khôi phục phiên; kiểm tra thêm thẻ được nhả khi đổi tài khoản.

Kết quả cuối: **27 E2E passed** (49.6s), gồm 9 tổ hợp vai trò × kích thước1440/768/390, trang tài khoản, kết nối thẻ, giữ phiên khi reload và thu hồi phiên. Sửa các kỳ vọng E2E cũ còn yêu cầu bộ chọn dự án trong không gian Admin đã bỏ, kiểm tra chuyển dự án bằng tài khoản có membership tương ứng. Không thay đổi dữ liệu demo.

Theo yêu cầu tiếp theo, thêm icon LogOut cạnh chữ Đăng xuất; icon trang trí aria-hidden, vẫn giữ tên nút rõ ràng cho trình đọc màn hình. Ở thanh bên thu gọn trên tablet, icon nằm trên chữ để không tràn. Bản xem trước Phân quyền dự án lần hai hiển thị bố cục trong khung web, chọn vai trò bằng hai ô Developer/Approver; chưa áp dụng vào mã nguồn.

Sau chỉnh icon: lint/typecheck/build, **176 unit** và **9 E2E** vị trí/icon/logout/reload cho ba vai trò ở1440/768/390 đều đạt. Không thay đổi tài khoản hay thẻ demo.

## Tập trung phân quyền vào Dự án & thành viên

**Web:** bỏ Phân quyền dự án khỏi menu ⋯ Người dùng; bỏ nút Gán vào dự án sau tạo tài khoản, thay bằng Xem tài khoản. Chi tiết tài khoản chỉ còn tên, liên kết về danh sách và bảng dự án/vai trò đã cấp, phân trang như trước; không có cột Thao tác hoặc form gán/gỡ, kể cả URL cũ `?assign=1`. Các thao tác quản lý mật khẩu/trạng thái/xóa tập trung ở menu ⋯ danh sách. Bỏ component quản lý trùng khỏi trang chi tiết, giữ nguyên dialog xác nhận đang dùng ở danh sách.

Gán/gỡ quyền chỉ tại Dự án & thành viên → chọn dự án → Thành viên. Sau thay đổi, vô hiệu cache danh sách/chi tiết người dùng để vai trò, số dự án và bộ lọc cập nhật ngay; không chờ hết cache30giây. Không triển khai bố cục ảnh phân quyền đã tạo trước đó vì màn riêng này đã được loại bỏ theo quyết định cuối.

**Backend:** không sửa API/schema/quyền, không thay membership của dữ liệu demo. Các thao tác ghi kiểm thử dùng dữ liệu mock riêng.

**Kiểm tra:** **18 E2E passed** gồm gán/gỡ quyền từ dự án, hủy gỡ không thay đổi quyền, chi tiết chỉ đọc cả URL cũ, đồng bộ bộ lọc sau cấp/thu hồi, desktop1440/mobile390; hồi quy tạo tài khoản/reset mật khẩu/vô hiệu hóa/kích hoạt/xóa/phân trang và các luồng Admin liên quan.

Lint/typecheck/build và **176 unit / 30 file** đều đạt với mã cuối. Không commit/push trong đợt này.

## Áp dụng giao diện Dự án theo bản xem trước đã chốt

**Web:** đổi tên menu/tiêu đề thành Dự án. Danh sách chỉ có tìm kiếm, tên dự án kèm icon thư mục và nút Tạo dự án mở modal; không có dấu > hoặc nút xem trùng. Bấm tên mở trang riêng có breadcrumb, tiêu đề và các tab Tổng quan / Thành viên / Chính sách APK / Phát hành / Thiết bị. Tab gạch chân hỗ trợ bàn phím và cuộn ngang trên điện thoại, không thay kiểu mặc định ở trang khác. Mục Dự án vẫn được tô sáng trong trang chi tiết.

Thành viên: tìm theo tài khoản, avatar chữ cái, nhãn Developer/Approver xanh dương/tím, nút Gỡ gọn trên từng dòng. Gán vai trò mở modal giữa màn hình, chọn tài khoản/vai trò rồi kiểm tra đúng người/role/dự án trước khi xác nhận gửi; đóng/hủy và gỡ đều giữ bước xác nhận, không đóng modal đang gửi. Thẻ thành viên điện thoại thu gọn, nhãn vẫn đọc được bằng trình đọc màn hình. Hai danh sách phân trang 10 mục, tìm kiếm đưa về trang đầu. Danh sách tài khoản hoạt động chỉ tải khi mở modal, đọc đủ các trang API 100 bản ghi để không bỏ sót tài khoản ở trang sau.

**Backend:** không thay schema/API/quyền. Không tạo/xóa dự án hay membership trên dữ liệu demo. Kiểm tra web thật bằng phiên Admin riêng: danh sách/chi tiết/thành viên, mở rồi hủy modal, ảnh desktop/mobile và không tràn ngang; chỉ đăng xuất phiên kiểm tra.

**Kiểm tra:** 176 unit, lint/typecheck/build đạt trước tinh chỉnh bố cục cuối; **17 E2E** liên quan đạt gồm tạo/hủy/tìm dự án, điều hướng tách trang, bàn phím tab, gán/gỡ/hủy và đồng bộ Người dùng, các hồi quy Admin. Bài UI mới tạo 13 dự án và 105 tài khoản trong mock, xác nhận phân trang dự án/thành viên và gán được tài khoản ngoài 100 bản ghi đầu. Hai kiểm tra bố cục desktop/mobile chạy lại sau tinh chỉnh cuối.

Mã cuối: lint/typecheck/build và **176 unit / 30 file** đạt; hai E2E UI chạy lại đều đạt, kiểm tra thêm chiều cao dòng thành viên mobile và trạng thái điều hướng dự án. Không commit/push trong đợt giao diện này.

### Bấm toàn bộ dòng dự án

Mở rộng link dự án phủ toàn bộ ô/dòng trên desktop và thẻ dự án trên điện thoại, gồm cả khoảng trống và phần padding. Giữ liên kết thật để dùng Tab/Enter hoặc mở tab mới; không thêm sự kiện giả trên hàng bảng, không đổi bảng dùng ở trang khác. Thêm nền hover nhẹ, không thêm dấu >. E2E bấm sát mép phải của dòng, quay lại rồi mở bằng Enter trên desktop/mobile; vẫn kiểm tra tạo/tìm/phân trang và gán vai trò.

Kết quả: lint/typecheck/build, **176 unit** và **2 E2E** desktop/mobile đều đạt. Dữ liệu demo không thay đổi.


### 2026-12-22 — Hoàn thiện chuyển thẻ cũ

Backend/bridge: thay công cụ legacy bằng khôi phục do chủ thẻ hoàn tất, Admin chỉ
duyệt; không gọi hạn mức, không sinh hoặc lưu PIN. Thêm API cho phép thay thẻ với
version/counter/idempotency và mở lại self-enrollment; giữ NVM/CAP nguồn, dữ liệu
xuất mã hóa và mọi lịch sử cũ. Khi mất phản hồi sau cá nhân hóa, retry cùng phiếu
trong 15 phút, hỗ trợ restart/login lại của chính chủ và đối soát ảnh. Kiểm tra
ba luồng native: PIN còn nhớ, khóa ba lần rồi khôi phục, mất phản hồi và restart.

CLI: chọn một Card ID rõ ràng, nhập mật khẩu/PIN cục bộ; backup đã thử restore là
điều kiện trước apply. Journal AES-GCM gắn Card ID, không dùng DPAPI/--show-pin,
không lưu PIN hoặc hash body PIN. Thẻ không có recovery và đã quên PIN được giữ
nguyên, dừng trước thu hồi. Chưa chạy công cụ lên thẻ demo thật.

Web: xuất lại OpenAPI và sinh type, không thêm màn hoặc thay bố cục. Đang chạy
kiểm thử tổng thể backend/native, web và Android; sẽ ghi số liệu sau khi hoàn tất.


Kết quả chốt (cùng phiên bản mã):
- Backend lint toàn bộ app/tests và mypy 86 file: đạt.
- Toàn bộ pytest với Oracle bật: 345 đạt, 2 lỗi môi trường vì web 5173 tắt,
  3 bỏ qua; bật web rồi chạy lại đúng 2 ca frame ký (success/locked): 2/2 đạt.
  Tổng cộng 347 ca backend/Oracle đã được xác nhận đạt. Ba ca bỏ qua gồm 2 reset
  PIN kiểu Admin legacy và 1 kiểm tra quyền tệp POSIX trên Windows.
- Ba ca chuyển thẻ đều đạt, gồm khóa ba lần/khôi phục, mất phản hồi rồi restart
  VM/login lại, giữ profile/byte ảnh/public key/lịch sử nguồn; thẻ mới còn ký được
  sau restart, cùng journal không tạo thêm thẻ/cổng.
- Web: lint/typecheck/build, 185 unit và toàn bộ 108 Playwright E2E: đạt.
- Android: assembleLiveDebug đạt; ép chạy lại 26 task với --rerun-tasks, 204 unit
  đạt, không lỗi/bỏ qua. Không cài APK mới vào Emulator trong đợt này.
- Đã xuất OpenAPI và sinh lại type. Không thay NVM, PIN, role, lịch sử hay tài
  khoản demo thật; việc chuyển thật cần chủ thẻ nhập PIN cục bộ hoặc hoàn tất
  khôi phục đã được provision từ trước. Không commit/push.

Log: `.runtime/replacement-full-backend.log`,
`.runtime/replacement-frame-rerun.log`, `.runtime/replacement-full-web.log`,
`.runtime/replacement-full-e2e.log`, `../build/replacement-android-rerun.log`.
Điều kiện chạy test native frame: web localhost:5173 phải sẵn sàng; backend và
bridge/thẻ của bài test vẫn dùng server, schema và NVM tách riêng.

## 2026-12-22 — Áp dụng Tổng quan Admin đã duyệt

### Backend
- Giữ hợp đồng `GET /admin/overview`, số liệu đếm trực tiếp tại PostgreSQL. Hoạt động gần đây lấy tối đa 5 mục sau khi lọc đăng nhập/đăng xuất thành công và sự kiện kỹ thuật; không xóa dữ liệu Audit, vẫn giữ cảnh báo bảo mật.
- `self_issued` giữ tên tương thích nhưng trả các thẻ ACTIVE có enrollment hoàn tất trong 14 ngày, gồm cả Admin cấp. Test loại enrollment chưa hoàn tất/thẻ thu hồi và giữ bộ lọc khóa hiện tại.
- Lint/mypy 86 file đạt; xuất lại OpenAPI và sinh type web. Toàn bộ backend: **322 passed, 30 skipped** (không bật các ca Oracle native opt-in; có ca legacy/khác nền tảng). Riêng API Tổng quan: **5/5 đạt**. Không chạy chuyển thẻ hay thử PIN trên dữ liệu thật trong task giao diện này.

### Web
- Bốn ô số liệu lên đầu, việc cần xử lý rút thành hàng với badge màu, hai khối Thẻ cấp gần đây/Hoạt động gần đây cân chiều cao; responsive và giữ trạng thái rỗng thật.
- Mọi số liệu/hồ sơ/ảnh/thời gian từ API. Làm mới 30 giây khi tab hiện, ngừng polling khi 401/403; invalidate Tổng quan sau thao tác quản lý thẻ/duyệt khôi phục, cùng các thao tác người dùng/dự án đã có.
- Nút phân vai trò mở Dự án; recovery mở đúng thẻ/tab; liên kết hồ sơ và nhật ký đúng trang. Không thêm nút tạo nhanh hay danh sách giả để lấp chỗ trống.
- Lint/typecheck/build đạt; **189 unit**, **110 E2E toàn web** đạt; sau bổ sung invalidation chạy lại **12 E2E** Tổng quan/tài khoản/thẻ/ký duyệt đạt.
- Kiểm tra trình duyệt riêng với web/backend thật: đối chiếu **9 tài khoản / 4 dự án / 3 thẻ ACTIVE / 0 cảnh báo** tại thời điểm chạy; bấm **9 liên kết**, không lỗi JavaScript, desktop 1440px/mobile 390px không tràn ngang. Giữ web 5173, backend 8001 và Oracle 8766 đang chạy.
- Log: `.runtime/admin-overview-backend-tests.log`, `admin-overview-web-unit.log`, `admin-overview-web-build.log`, `admin-overview-e2e.log`, `admin-overview-actions.log`. Ảnh kiểm tra thật: `.runtime/admin-overview-desktop.png` và `.runtime/admin-overview-mobile.png`.

## 2026-12-22 — Bộ nhập PIN sáu ô dùng chung

### Web / giao diện bridge
- Thay toàn bộ ô PIN trong các flow connect, change-pin, enroll, reset-pin, sign, revoke-approval, profile-consent và 10 ô console bằng sáu ô trực quan, giới hạn 6 số; giữ nhãn truy cập, che mã, dán/sửa/xóa và không tự submit khi đủ mã.
- Kiểm tra bằng `node tools/test_pin_slots.cjs`: 7 flow trên 1440px và 390px, gõ quá 6 ký tự/nonnumeric, dán mã, Backspace/Delete, PIN thiếu/nhập lại sai, reveal, clear sau kết quả/lỗi, trạng thái khóa sau 3 lần sai giả lập, và console có đúng 10 bộ nhập PIN. API tách riêng, không dùng thẻ/PIN người dùng.
- `node tools/test_change_pin_layout.cjs` đạt cả desktop/mobile qua tài nguyên bridge đang chạy: form căn giữa dọc, xác nhận PIN, xóa dữ liệu và không gọi connect ngầm. Ảnh kiểm tra: `.runtime/pin-slots-1440.png`, `.runtime/pin-slots-390.png`.
- Đã nạp lại bridge 8766; web 5173 và Oracle vẫn chạy. Không đổi mã thẻ, PIN, dữ liệu applet hay tài khoản demo.

### Backend / kiểm tra tích hợp
- Mở whitelist đúng 2 tài nguyên UI dùng chung ở frame và console; không thay hợp đồng API hay cơ chế xác thực/quyền.
- Targeted HTTP tests frame/console: 11 đạt; ruff app/tests/hai router tài nguyên và mypy app đạt; JS syntax check đạt.
- Native Oracle opt-in: `test_browser_operates_native_card_and_changed_pin_profile_survive_restart` đạt (1/1). Browser nhập sai, nhập đúng, đổi PIN và đối soát profile/PIN sau restart trên NVM/schema kiểm thử tách riêng. Log `.runtime/pin-slots-native.log`.
- Đang chờ toàn bộ pytest hồi quy kết thúc; log `.runtime/pin-slots-backend-tests.log`.

Kết quả chốt bộ nhập PIN sáu ô: toàn bộ pytest backend **323 passed, 30 skipped**, không lỗi; 30 ca bỏ qua là opt-in native/legacy/khác nền tảng. Ngoài bộ mặc định, đã chạy riêng native Oracle browser/PIN change/restart **1/1 đạt**. OpenAPI xuất lại có checksum không thay đổi. Hai lối phục vụ pin-input.js/css trên bridge đang chạy đều trả 200; kiểm tra frontend đủ 7 flow × 2 kích thước và 10 ô console đạt. Không sửa mã app Android trong đợt UI web này.

## 2026-12-22 — Multi-agent điều tra sự cố và PDF tổng hợp

### Backend / collector
- Hoàn thiện migration 0023, API scoped/idempotent/versioned, encrypted durable queue, collector runner-bound và hai investigator song song + reviewer qua 9Router `cx/gpt-6.1-sol`. Công cụ đọc có allowlist/schema, ngân sách token/lượt/deadline; giữ kiểm tra quyền sau khi người dùng rời trang hoặc quyền bị gỡ.
- Bằng chứng có che bí mật, giới hạn kích thước, gắn hash và thời điểm; runtime chỉ gán khi đúng APK/current version/UID riêng. Worker và collector được launcher bật độc lập với trình duyệt. Không có lệnh ký/cài/gỡ/chạy app trong công cụ agent.
- PDF Times New Roman nội dung 13pt; thời gian trong tên file là lúc agent chốt báo cáo, giờ Việt Nam. Endpoint PDF mặc định attachment; web dùng bytes để tự lưu, đã sửa lỗi attachment trả tệp rỗng trong trình duyệt. Giữ phiên bản và nội dung báo cáo đã lưu; không gọi lại model khi tải.
- Đã tạo bản sao DB mã hóa trước migration ở `.runtime/diagnostics/before-0023-20261222T113934Z.pgdump.enc`, kiểm tra giải mã đối chiếu dump thành công; không lưu dump rõ hoặc copy khóa vào archive này. Giữ nguyên NVM và bridge.
- Ruff và mypy app 99 file đạt. Toàn bộ pytest **350 passed, 37 skipped**, không lỗi. Sau cập nhật font/tên file và binary download, nhóm kiểm thử điều tra riêng **18 passed, 1 skipped** (live AI opt-in).
- Gọi thật ba agent qua 9Router thành công trên schema thử riêng; kiểm thử browser + HTTP thật + collector + ba agent thật + tải PDF + tên file theo timestamp chốt báo cáo **1/1 đạt**. Đã rời trang giữa lúc chạy rồi quay lại; không đổi trạng thái triển khai. Emulator không sẵn sàng trong lượt này, case kết thúc PARTIAL với bằng chứng thiếu được thể hiện đúng. Không nhận đây là kiểm thử log crash thực tế hay cài APK mới.
- PDF đọc/render được 3 trang, font nhúng TimesNewRomanPSMT; nội dung 13pt, nhãn phụ 12pt, tiêu đề 16/22pt, không mất dấu tiếng Việt. Đã xem ảnh trang đầu và cuối.

### Web
- Thêm trang điều tra từ chi tiết triển khai/yêu cầu; trạng thái màu, tiến trình ba agent, nhận định có liên kết bằng chứng, mục thông tin thiếu và một nút tải báo cáo tổng hợp. Phân trang case/bằng chứng trên 10 mục. Responsive desktop/mobile, không dùng HTML do model sinh ra.
- Developer có thể tạo rollback bằng form hiện có khi có baseline thực và ngữ cảnh chưa thay đổi. Approver chỉ thấy liên kết khi yêu cầu rollback đã tồn tại; Admin thuần không có thao tác mở điều tra/ký/rollback.
- Lint/typecheck/build đạt; **196 unit tests** đạt. **19 E2E** giao diện điều tra + hồi quy ký duyệt/từ chối/triển khai/PIN qua mock đạt; các ca live AI không được thay bằng mock khi báo kết quả thật.
- Log: `.runtime/diag-backend-full.log`, `diag-final-tests.log`, `diag-live.log`, `diag-browser-e2e.log`, `diag-web-unit.log`, `diag-e2e-final.log`. Ảnh/PDF kiểm tra: `.runtime/diagnostics/live-web-desktop.png`, `live-web-mobile.png`, `live-web.pdf`, `live-web.json`.
- Bản demo đang không có lượt triển khai thích hợp cho tài khoản demo Developer/Approver nên không chèn bản triển khai giả vào DB demo. Lượt E2E thật dùng schema test cô lập, có HTTP/collector/model thật. UI hiện sẵn cho những lần triển khai tiếp theo.
- Dependency mới: httpx runtime cho gateway; reportlab tạo PDF Unicode. Dev thêm pypdf/pymupdf để kiểm tra text/font/render, types-reportlab cho mypy. Không tải/cài runtime, database hoặc công cụ hệ thống; chỉ dùng uv/npm đang có.

Chốt kiểm tra sau thay đổi font và timestamp: **6/6 E2E điều tra/tải file đạt**; ca browser với ba agent thật kiểm tra tên file bằng thời điểm hoàn tất đã lưu (trễ hơn 1 giây rồi mới bấm tải) và đối chiếu bytes tải về với HTTP response. Ruff/mypy/lint/typecheck/build đều đạt. Đã nạp backend/worker cuối; web 5173, backend 8001, Oracle 8766 và 9Router 20128 đều HTTP 200. Chỉ đóng các server thử nghiệm 4173/5183/18101. Giữ web và Oracle đang chạy.

## 2026-12-22 — Hiệu ứng thẻ cá nhân

### Web
- Thêm lớp sáng nhẹ theo màu thẻ và ánh sáng lướt một lần khi hover; thẻ nhấc nhẹ, bóng đổ mềm. Áp dụng cho cả Developer (indigo) và Approver (teal), giữ dữ liệu và bố cục hiện có.
- Chỉ chuyển động với chuột/pointer chính xác và khi người dùng cho phép motion; thiết bị cảm ứng và reduced-motion giữ thẻ tĩnh. Lớp trang trí không bắt sự kiện chuột, không thêm dependency hoặc vòng animation liên tục.
- Lint/typecheck/build đạt; 196 unit tests đạt. Kiểm tra trực quan hai role, text giữ nguyên, hover/shine, reduced-motion và màn hình cảm ứng 390px không tràn ngang đạt. Ảnh và log ở `.runtime/card-effects-*`.

## 2026-12-22 — Thẻ nghiêng theo chuột và bật dịch vụ

### Web
- Thêm theo dõi con trỏ bằng requestAnimationFrame, độ nghiêng giới hạn ±2° hai trục và vùng sáng theo chuột. Đo trên wrapper đứng yên để tránh rung do hình thẻ đang biến đổi; rời/hủy con trỏ hoặc đổi reduced-motion thì hủy frame chờ và trả về trung tâm.
- Không render React lại theo từng lần chuột di chuyển; cảm ứng/reduced-motion/môi trường thiếu matchMedia giữ giao diện tĩnh. Giữ nguyên nội dung thẻ và quyền các role.
- Lint/typecheck/build và 196 unit tests đạt. Browser kiểm tra hai role, bốn góc nghiêng, giới hạn góc, wrapper không thay đổi kích thước, trở về trung tâm, reduced-motion, cảm ứng 390px và cleanup khi chuyển trang đều đạt. E2E thẻ Developer hiện có 1/1 đạt. Log/ảnh `.runtime/card-tilt-*`.
- Theo điều chỉnh của người dùng, dừng phần mở app Android; đã bật web 5173, backend 8001, Oracle Simulator/bridge 8766 và 9Router 20128, các HTTP health/landing đều 200. Không sửa mã Android.

## 22–23/12/2026 — Developer ký xác nhận trước khi gửi duyệt

### Backend và Oracle
- Thêm challenge riêng và bằng chứng Developer có mã hóa, bắt buộc với submit/resubmit; ràng buộc đúng người, phiên, nội dung và revision. Kiểm tra và gửi duyệt trong cùng giao dịch, chống dùng lại/cross-session/cross-request/đổi nội dung. Approver ký riêng, không dùng xác nhận Developer làm approval.
- Dùng APDU AUTH_PROOF sẵn có với nonce ràng buộc digest nội dung và domain riêng; không thay CAP, NVM, Card ID hoặc khóa thẻ cũ. PIN chỉ xử lý ở bridge cục bộ. Sai ba lần giữ trạng thái khóa qua restart.
- Migration 0024 đã áp dụng sau bản sao DB mã hóa .runtime/before-0024-20261222T165434Z.pgdump.enc được kiểm tra giải mã; số lượng users/cards/card_keys/release_requests/approvals/artifacts cũ không đổi.
- Ruff và mypy đạt. Toàn bộ backend: 362 passed, 40 skipped (native opt-in). Ba kiểm thử Oracle riêng đạt: nhập sai/đúng PIN và ký, khóa ba lần qua restart, giao diện PIN thật trên trình duyệt 390px không lộ PIN và không tràn ngang. Log .runtime/submission-*.log.

### Web
- Lưu bản nháp trước, rồi Ký xác nhận và gửi duyệt qua modal và PIN sáu ô trong iframe cục bộ. Gửi lại cũng phải ký. Bỏ đường auto-submit không có chữ ký trong RequestEditor; React đối chiếu bằng chứng với backend trước khi báo thành công.
- Chi tiết yêu cầu hiển thị xác nhận Developer và thời gian riêng. Luồng Approver, quyền triển khai và lịch sử cũ giữ nguyên. Android chưa thêm giao diện ký Developer; API từ chối client gửi body cũ thiếu bằng chứng.
- Lint/typecheck/build đạt; 200 unit tests và 19/19 E2E trình duyệt đạt, gồm Developer gửi/gửi lại/rollback, Approver ký độc lập, duyệt hai người, khóa phát hành, từ chối, sai thẻ và triển khai giả lập. Kiểm tra bổ sung 13/13 bài backend sau thay đổi cuối cũng đạt.
- Backend, web và bridge đã nạp bản mới; các HTTP health trả 200. Không đổi 9Router hay mã AI.

- Chạy bổ sung bằng CAP không hạn mức hiện hành: 4/4 kiểm thử Oracle đạt (ký Approver và ba bài Developer/PIN/restart/frame), log .runtime/submission-current-cap.log. Thẻ legacy V3 cũng qua ba bài Developer trước đó. Máy chủ thử 4173 đã đóng; web 5173, backend 8001 và bridge 8766 tiếp tục hoạt động. Route ký mới trên backend đang chạy trả 401 khi chưa đăng nhập (không mở công khai).
