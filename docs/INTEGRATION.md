# Bàn giao kết nối cho nhóm web/app

Hai bản kiến trúc bàn giao riêng hiện tại: [Web](WEB_ARCHITECTURE.md) và [App Android](APP_ARCHITECTURE.md). App mục tiêu là Android Emulator đi qua ADB reverse tới bridge trên laptop; desktop là lựa chọn có thể tích hợp cùng API. Hai bản mô tả màn hình, role, ma trận quyền, luồng chuyển request/job giữa web/app và những API còn cần bổ sung.

Applet V2 bắt buộc grant từng thao tác dữ liệu/ký và có archive xác nhận bằng chữ ký để tiếp tục sau 32 biên nhận. Frontend dùng API mức nghiệp vụ của bridge, không tự xử lý grant/APDU. Chi tiết ở [CARD_CONTROLS.md](CARD_CONTROLS.md).

Backend mặc định `http://127.0.0.1:8000`; bridge `http://127.0.0.1:8765`. Chỉ phục vụ loopback trong bản dev. Swagger tại `/docs`, schema tại `/openapi.json`; bản schema xuất tĩnh ở `docs/contracts`.

## Khởi động

1. Tạo `.venv` bằng Python 3.12, `python -m pip install -r requirements.lock.txt` trong venv.
2. Chạy `.venv\Scripts\python.exe -m releasepass.bootstrap`. Không reset dữ liệu nếu đã khởi tạo.
3. Chạy `.venv\Scripts\python.exe -m releasepass.dev` để mở Oracle Simulator, backend và bridge.
4. Tài khoản demo/password ngẫu nhiên: `data/demo-credentials.json`. Pairing token: `data/bridge-token.txt` (bridge tạo khi khởi tạo). Đây là file riêng của môi trường dev, không commit, không hardcode vào source frontend hoặc URL.
5. Dùng đầu đọc `Oracle Java Card PCSC Reader 0` trả về từ `GET /readers`. Oracle nạp ảnh thẻ tại `data/oracle-card/card.nvm` khi khởi động. Bridge giữ quyền exclusive trong phiên thao tác thẻ.

Build applet bằng `.venv\Scripts\python.exe scripts\build_card.py`. Toolchain mặc định là Oracle Tools 26.0, JDK 25 với `--release 8`, CAP target Java Card 3.0.5. VS Code là trình soạn thảo. Các schema API hiện có tiếp tục là hợp đồng cho nhóm web/app.

Dừng riêng thẻ bằng `.venv\Scripts\python.exe -m releasepass.oracle_runtime stop`, chạy lại bằng `... -m releasepass.oracle_runtime start`. Đã kiểm tra giữ identity, private key, khóa PIN và counter qua process restart. Nếu ảnh NVM thiếu/hỏng hoặc CAP khác manifest, runtime báo lỗi để xử lý phục hồi hoặc migration có quản trị. Cấu hình cài đặt và giấy phép nằm trong `ORACLE_SETUP.md` ở thư mục gốc.

## Header và CORS

- Backend: `Authorization: Bearer <login-token>`.
- Bridge: cùng Authorization **và** `X-Bridge-Token: <local-pairing-token>`.
- Đường backend `/cards/{id}/access` cần thêm `X-Card-Session`, token này được bridge giữ sau verify thành công. Các giao diện chỉ cần dùng bridge `/session` để quan sát trạng thái hiện tại.
- Origins dev mặc định: `http://127.0.0.1:8000`, `http://localhost:3000`, `http://127.0.0.1:3000`. Đổi bằng RELEASEPASS_ORIGINS, danh sách ngăn bởi dấu phẩy, cấu hình giống nhau cho hai service. Bridge từ chối Origin không nằm trong danh sách, kể cả khi có token.
- Web sản phẩm ưu tiên chuyển thao tác PIN/thẻ sang app Android hoặc workstation tin cậy. Web demo cục bộ có ô PIN để thử trên laptop; không public cách này lên website bất kỳ. Swagger bridge là công cụ dev cục bộ để kiểm tra.
- Không log request body của login/PIN; khi render dữ liệu người dùng phải escape bình thường, không chèn thẳng vào HTML.

## Luồng cấp thẻ

1. Admin login backend, lấy user_id của Approver từ GET /users; kiểm tra đã có APPROVER membership.
2. App/bridge GET /readers, POST /connect với reader name chính xác trả về. Applet mới chưa cá nhân hóa.
3. Admin POST bridge /enrollments/prepare `{"user_id":"UUID"}`. Backend tạo signed enrollment ticket 5 phút.
4. Chủ thẻ nhập PIN trên máy tin cậy: POST bridge /enrollments/personalize `{"enrollment_id":"UUID","pin":"123456"}`. PIN ví dụ chỉ dùng cho test.
5. Bridge gửi APDU 70; thẻ kiểm tra chữ ký backend, sinh khóa P-256, ghi identity/PIN và ký proof. Bridge gửi public key/proof tới backend để ACTIVE thẻ, rồi disconnect.
6. Retry personalize cùng enrollment nếu mất response có thể dùng PIN đọc lại enrollment proof; nếu phiên bridge hoặc ticket bị mất/hết hạn, không tự xóa thẻ để thử lại: báo lỗi và xử lý cấp lại có quản trị.

Thiết lập PIN là thao tác của chủ thẻ trong phiên cấp do admin tổ chức. Cần một workstation cấp đáng tin cậy; applet giả lập không có màn hình/keyboard riêng để bảo vệ PIN khỏi chính máy host.

## Luồng dùng thẻ

1. Approver login bằng tài khoản của mình, POST /connect.
2. POST /verify-pin tới bridge. Bridge kiểm tra card/user khớp và thẻ ACTIVE trước khi gửi PIN.
3. Thẻ chỉ ký AUTH_PROOF sau PIN và chỉ một proof cho một quyền VERIFY. Backend xác minh và tiêu thụ challenge trong transaction.
4. Poll GET bridge /session để xem trạng thái. Khi revoke, đổi quyền, logout, timeout hoặc mất thẻ thì UI chuyển về chưa xác thực và ngừng thao tác phụ thuộc thẻ.
5. POST /disconnect khi rút thẻ/đăng xuất ứng dụng. Backend POST /auth/logout khi kết thúc phiên tài khoản.

## Luồng quản trị

POST /users, /projects và /projects/{id}/members dành cho ADMIN. POST /cards/{id}/revoke bắt buộc reason. Cấp lại qua enrollment mới sẽ thu hồi thẻ ACTIVE cũ trong cùng transaction. Không xuất/xóa public key lịch sử.

GET /audit-events dành cho ADMIN, có limit 1–500. Auditor theo project dùng GET /projects/{id}/history, /history.csv và GET /devices/{id}/deployments. API artifact, yêu cầu, ký duyệt, hủy và rollback có trong [PHASE34.md](PHASE34.md) và [PHASE56.md](PHASE56.md).

## Mã lỗi cần map trên UI

AUTH_REQUIRED/AUTH_INVALID; FORBIDDEN; LOGIN_RATE_LIMITED; BRIDGE_PAIRING_REQUIRED; ORIGIN_FORBIDDEN; READER_NOT_FOUND/READER_BUSY/NO_CARD/CARD_REMOVED; APPLET_NOT_FOUND/APPLET_PROTOCOL_MISMATCH; PIN_INVALID kèm retries; CARD_BLOCKED; CARD_OWNER_MISMATCH; CARD_SESSION_EXPIRED; CARD_REVOKED; ENROLLMENT_PENDING/EXPIRED/MISMATCH; SIGNATURE_INVALID; CHALLENGE_UNAVAILABLE; BACKEND_UNAVAILABLE.

Không tự retry PIN hoặc lệnh có tác dụng phụ. Lỗi backend offline phải chặn thao tác có quyền, không dùng kết quả verified cũ để bỏ kiểm tra.

## Bổ sung phase 3–6

Backend/bridge version 0.6.0. Mutation phase 4–6 dùng Idempotency-Key theo tài liệu của từng luồng. PIN profile/change/sign gửi bridge. APK upload là raw bytes với Content-Type application/octet-stream và project_id query, backend kiểm tra bằng Android apksig. Runner token dành riêng cho API /runner, UI dùng login token để prepare và xem trạng thái.

Web cần triển khai kho APK, request/revision, challenge, bằng chứng approval, chọn đích/runner, job state, hủy và rollback, lịch sử/CSV. App cần đọc/sửa/sync hồ sơ, đổi PIN, hiển thị descriptor gốc, ký bằng PIN mới nhập, khôi phục từ receipt và tích hợp runner. Hai nhóm lấy schema 0.6.0 ở docs/contracts và dùng các mẫu luồng trong PHASE34.md/PHASE56.md.

## Demo và gọi runner cục bộ

APK native Android dùng cùng API, có source trong android-demo và launcher scripts/open_android.py. Launcher thiết lập ADB reverse cho hai cổng 8000/8765 để app gọi 127.0.0.1 trên Android tới loopback laptop. Không cần đổi Host/Origin allowlist của bridge. Xem [ANDROID_DEMO.md](ANDROID_DEMO.md).

PIN có chu kỳ mặc định 180 ngày. Card trả pin_change_required/pin_expires_at/pin_validity_days. Admin dùng POST /cards/{id}/pin-policy, xem cảnh báo qua GET /cards/pin-notices. Bridge /verify-pin khi quá hạn trả verified=false, pin_verified=true, pin_change_required=true. UI mở form đổi PIN và vẫn cho gọi /change-pin bằng PIN cũ/mới. Map PIN_REUSED và PIN_CHANGE_REQUIRED theo hướng dẫn trong [PIN_POLICY.md](PIN_POLICY.md). Backend chỉ gia hạn sau proof bộ đếm đổi PIN từ applet.

Khóa ký có hạn và tự rollover trong applet khi chủ thẻ xác thực PIN sau hạn. API Card trả key_status, key_expires_at, key_days_remaining, key_validity_days; cảnh báo ở GET /cards/key-notices. Map CARD_KEY_EXPIRED thành yêu cầu xác thực PIN để tự thay khóa; không khóa nút xác thực PIN chỉ vì key_status=EXPIRED. Các nút ký/cài bằng khóa cũ phải khóa. Admin chỉ đặt chu kỳ qua POST /cards/{id}/rotation-policy; bridge xử lý key-rotations/complete trước auth. Xem [KEY_LIFECYCLE.md](KEY_LIFECYCLE.md).

`scripts/open_lab.py` mở `/demo/lab.html` với các tài khoản lab. Xem [PHASE7.md](PHASE7.md) để chạy thử và xem giới hạn kiểm thử giao diện.

Bridge bổ sung `POST /deployments/{deployment_id}/run`. Web gửi login token của đúng Operator đã chuẩn bị job và pairing như các API bridge khác. Bridge kiểm tra membership hiện hành, runner binding rồi gọi LocalRunner. Token runner chỉ nằm ở máy runner, không đưa vào JavaScript. Endpoint trả deployment hiện tại; dùng cùng ID để đối soát sau timeout. Không tạo job mới chỉ vì mất phản hồi.
