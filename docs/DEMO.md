# Thử ReleasePass phase 0–7 trên Oracle

## Web hiện tại: tạo thẻ và PIN 6 số

**Hồ sơ/ảnh theo quyền mới:** Admin nhập hồ sơ và chọn ảnh ngay trong form cấp thẻ. Form nhận ảnh PNG/JPEG hợp lệ, dung lượng lớn hơn 0; không còn giới hạn 32.000 byte đối với ảnh gốc. Ảnh lớn được tự thu nhỏ/nén trên laptop thành bản sao phù hợp với bộ nhớ thẻ và có xem trước. Tệp gốc không bị thay đổi. Thông tin được ghi lên thẻ và mã hóa; ảnh được đồng bộ lên DB để web hiển thị.

Với thẻ đã cấp: Admin vào **Thẻ và chính sách → Quản lý thẻ và hồ sơ**. Trong khung bên dưới, chủ thẻ nhập PIN ở **Xác thực chủ thẻ và đọc hồ sơ**, Admin sửa nội dung/chọn ảnh/lý do, rồi chủ thẻ nhập lại PIN ở **Chủ thẻ xác nhận PIN và lưu thay đổi**. Sau mỗi lần đọc/ghi, bridge ngắt thẻ và xóa trạng thái PIN. PIN không được gửi tới backend; backend kiểm bằng chứng ECC từ applet và ghi audit.

Approver tại **Thẻ của tôi** chỉ được sửa **email**, xem hồ sơ và đọc ảnh. Không còn ô chọn/tải ảnh. Họ tên, đơn vị, chức vụ, ảnh do Admin quản lý. Mã nhân viên trên thẻ hiện tại cố định; cần đổi thì cấp lại thẻ.

Mở `http://127.0.0.1:5173`. Admin vào **Thẻ và chính sách → Quản lý thẻ và hồ sơ**. Trong khung thao tác, nhập tên rồi bấm **Tạo thẻ trống → Dùng thẻ này**. Chọn chủ thẻ có role Approver, điền hồ sơ và PIN đúng **6 chữ số** hai lần, rồi bấm **Cấp thẻ và tạo PIN**. Tạo thẻ trống chưa đồng nghĩa đã cấp cho một tài khoản.

Mỗi thẻ mới có file `data/oracle-cards/<slot-id>/card.nvm` và bản CAP riêng. **Thẻ hiện tại (ban đầu)** vẫn dùng `data/oracle-card/card.nvm`. Chọn lại thẻ trong danh sách để đổi thẻ đang đặt vào cùng đầu đọc Oracle PC/SC; phiên PIN cũ kết thúc. Chỉ Admin được tạo/chuyển thẻ và không thể chuyển khi đầu đọc đang do phiên khác giữ. Backup toàn hệ thống bao gồm tất cả các ảnh thẻ và danh sách chọn thẻ.

Approver đổi PIN tại tab riêng **Đổi PIN**. PIN mới phải đúng 6 số, khác PIN hiện tại và lần đổi liền trước; dữ liệu được mã hóa lại. Thẻ cũ đang dùng PIN dài hơn vẫn cho nhập PIN cũ để chuyển sang PIN 6 số. Không reset hoặc cài đè applet lên thẻ cũ.

Để APK có màn hình và biểu tượng trên Android, Developer dùng `build/demo-apk/ReleasePass-v1-UI.apk` hoặc `ReleasePass-v2-UI.apk`. Với thiết bị đã có bản 1, tạo yêu cầu nâng cấp bằng v2-UI, ký duyệt và triển khai theo luồng bình thường. `ReleasePass Preview` là package thử giao diện riêng, không phải bằng chứng đã triển khai package của dự án.

Tài khoản mọi role có tab **Đổi mật khẩu** cho mật khẩu web. Đổi thành công kết thúc tất cả phiên đăng nhập, không đổi PIN thẻ.

Hiện thẻ demo đã nâng lên **V3** với hồ sơ/chức vụ/ảnh mã hóa và hạn mức ký; backend/bridge/runner đã tương thích, giao diện giữ nguyên. Lượt duyệt mới tốn 1 lượt, ký hủy không tốn. Đã cấp 100 lượt qua Admin + PIN/ECC, nghiệm thu cài/rollback/hủy còn 96. Xem [CARD_V3.md](CARD_V3.md) và [nghiệm thu V3](validation/V3_VALIDATION.md). Các mô tả V2 phía dưới là nền tảng được V3 kế thừa.

## Web demo phát hành

V2 có nút lưu lịch sử/giải phóng bộ nhớ và xem biên nhận từ tất cả thẻ. Khi đầy 32 ô, bridge tự archive có ACK rồi ký tiếp; counter không reset. Các lệnh dữ liệu/ký được applet kiểm tra grant do backend ký. Đọc [CARD_CONTROLS.md](CARD_CONTROLS.md) trước khi tích hợp APDU trực tiếp.

Chạy `& 'D:\JavaCard\.venv\Scripts\python.exe' 'D:\JavaCard\scripts\open_lab.py'` để mở web demo tối giản. Trang có tạo yêu cầu, xem descriptor, ký duyệt/hủy, cài lên Emulator, rollback ký riêng, lịch sử, hồ sơ và biên nhận. Android Emulator cần đang chạy khi cài. Xem [PHASE7.md](PHASE7.md) để có kịch bản bấm, lệnh bật Emulator, bằng chứng E2E và cách xử lý lỗi.

Demo phát hành đã kiểm tra handler JavaScript với Oracle/PCSC/HTTP/runner/Emulator thật. Quyền điều khiển trình duyệt bị tắt ở lần kiểm tra này, nên chưa kiểm tra trực quan bố cục trang lab mới.

Demo có dòng hạn khóa và mục **Admin: chu kỳ hệ thống tự thay khóa**. Admin đặt 1–365 ngày rồi lưu. Khóa hiện tại có thể hết hạn sớm khi rút ngắn chu kỳ; tăng chu kỳ không gia hạn khóa cũ. Khi đến hạn, điền PIN và bấm **Xác thực PIN và đọc hồ sơ / biên nhận** như bình thường: bridge tự yêu cầu applet sinh khóa mới, backend đăng ký và mở phiên mới. Xem [KEY_LIFECYCLE.md](KEY_LIFECYCLE.md). Không cần Admin cấp lại thẻ mỗi kỳ.

## Giao diện thẻ trực quan

PIN mặc định có chu kỳ đổi 180 ngày, cảnh báo trước 14 ngày. Mục **Admin chỉnh chu kỳ đổi PIN** ở đầu trang lab cho chọn 1–365 ngày. Khi đã đến hạn, phần **Đổi PIN và mã hóa lại dữ liệu** tự mở. Điền PIN cũ ở ô PIN phía trên, nhập PIN mới hai lần và bấm **Đổi PIN**, rồi kết nối/xác thực lại. Thẻ từ chối PIN hiện tại và PIN của lần đổi gần nhất. Xem [PIN_POLICY.md](PIN_POLICY.md).

Mở PowerShell tại `D:\JavaCard` và chạy lệnh sau.

```powershell
.\.venv\Scripts\python.exe scripts/open_demo.py
```

Trình duyệt mở `http://127.0.0.1:8000/demo/` bằng tài khoản `approver` của môi trường dev. Giao diện tự tìm đầu đọc Oracle và kết nối applet. Bấm **Điền PIN demo**, rồi **Xác thực PIN** để kiểm tra chữ ký từ thẻ qua backend. Có thể đọc lại thông tin, ngắt/kết nối lại thẻ và đăng xuất ở góc phải.

Mã PIN demo chỉ được chuyển từ file dev vào bộ nhớ trang và gửi qua bridge cục bộ khi bấm xác thực. Token đăng nhập và pairing được giữ trong `sessionStorage` của tab để tải lại trang. Nhật ký UI chỉ giữ mô tả thao tác trong phiên, riêng audit của backend tiếp tục lưu như trước. URL fragment khởi tạo được xóa ngay sau khi trang tải. Dùng **Ngắt kết nối thẻ** hoặc **Đăng xuất** khi kết thúc để nhả đầu đọc độc quyền.

Mở trực tiếp `/demo/` cũng có thể đăng nhập thủ công bằng mật khẩu trong `data/demo-credentials.json` và mã pairing trong `data/bridge-token.txt`. Thông tin thẻ/PIN được xử lý qua các API hiện có.

## Môi trường demo

Hiện có thẻ demo ACTIVE của tài khoản `approver`. PIN và chữ ký challenge đã được kiểm tra qua backend/bridge/Windows PCSC. Oracle Simulator chạy nền và giữ thẻ trong ảnh NVM khi dừng/chạy lại. Nhóm web/app tích hợp qua các API bên dưới.

Từ terminal tại `D:\JavaCard`, chạy `.venv\Scripts\python.exe -m releasepass.dev` để mở runtime thẻ và hai API.

Muốn xem log Oracle trong PowerShell hiện tại, chạy `... -m releasepass.oracle_runtime stop`, sau đó `... -m releasepass.oracle_runtime start --console`. Giữ PowerShell mở trong lúc dùng thẻ, nhấn Ctrl+C để dừng và lưu thẻ. Hai Swagger bên dưới dùng để thao tác API.

## Thử bằng Swagger

1. Mở backend: http://127.0.0.1:8000/docs. Dùng `POST /auth/login` với username `approver`, password trong `data/demo-credentials.json`. Lấy `access_token` từ kết quả đăng nhập.
2. Mở bridge: http://127.0.0.1:8765/docs. Trong Authorize, điền cả Bearer token vừa lấy và `X-Bridge-Token` từ `data/bridge-token.txt`.
3. Gọi `GET /readers`, rồi `POST /connect` với `{"reader":"Oracle Java Card PCSC Reader 0"}`.
4. Gọi `POST /verify-pin` với PIN trong `data/demo-card.json`, dạng `{"pin":"<PIN của bạn>"}`. PIN chỉ gửi tới bridge cục bộ.
5. Gọi `GET /session`: `verified` và `backend_authenticated` phải là `true`.
6. Gọi `POST /disconnect` để kết thúc phiên, sau đó `POST /auth/logout` trên backend.

Các file trong `data` chứa bí mật dev cục bộ; không chép token/PIN/password vào tài liệu của nhóm hoặc commit Git. Không dùng các lệnh diagnostic HMAC/PBKDF2 để gửi PIN thật.

## Điều đã kiểm tra và giới hạn

UI có kiểm tra riêng bằng `node --test tests/demo_ui.test.cjs`. Đặt `$env:RELEASEPASS_NATIVE_UI='1'` trước lệnh để chạy thêm luồng UI handler qua backend/bridge và thẻ Oracle thật. Bài native chờ 6,5 giây trước và sau xác thực để kiểm tra trạng thái khi người dùng tạm dừng thao tác. PC/SC dùng transaction ngắn quanh mỗi APDU, kết nối vẫn giữ chế độ độc quyền. Windows có thể reset thẻ nếu giữ transaction quá 5 giây mà thiếu thao tác. [Tài liệu SCardBeginTransaction](https://learn.microsoft.com/en-us/windows/win32/api/winscard/nf-winscard-scardbegintransaction)

Bộ kiểm tra phase 0–6 và các bài Oracle/PCSC đã đạt, xem PHASE_STATUS.md và build/reports. Bốn bài JavaScript đạt, gồm luồng UI handler qua Oracle/Windows PCSC và khoảng chờ trước/sau xác thực. Bản xem trước trong ứng dụng đã thử bấm kết nối, điền PIN demo và xác thực thành công. Crypto probe trên Oracle/Windows PCSC đạt, gồm HMAC native, CardHmac, PBKDF2, AES và ECDSA. Luồng tạo approver/cấp thẻ/PIN sai/PIN đúng/auth proof/reset/revoke/chặn dùng lại đạt 7 bước. Thẻ demo ACTIVE được cấp riêng bằng `scripts/demo_card.py`.

Kiểm tra lưu trạng thái bằng `.venv\Scripts\python.exe scripts/check_demo_restart.py`. Script dừng/chạy lại runtime, đối chiếu cùng cardId/public key/retries, rồi xác thực lại qua API. Có thể điều khiển riêng thẻ bằng `... -m releasepass.oracle_runtime stop` và `... start`. Ảnh NVM nằm tại `data/oracle-card/card.nvm`.

Helper `scripts/demo_card.py` dùng để cấp thẻ mới khi ảnh thẻ chưa cá nhân hóa. Sau restart bình thường, dùng lại thẻ và PIN hiện có. Đổi CAP hoặc phục hồi ảnh thiếu/hỏng cần quy trình quản trị theo [ORACLE_SETUP.md](../ORACLE_SETUP.md).

Phase 3–6 đã triển khai ở applet, backend, bridge và runner. Sau xác thực, bấm Đọc hồ sơ & biên nhận ở cuối màn hình demo để đọc dữ liệu thực tế. Luồng API ký/cài/hủy/rollback có trong PHASE34.md và PHASE56.md. Chạy scripts/phase36_acceptance.py khi muốn nghiệm thu lại toàn bộ bằng fixture lab, script sẽ cập nhật PIN demo và policy. File data/demo-card.json lưu PIN dev mới cho open_demo.py.

Thẻ phase 2 được giữ riêng tại data/oracle-card-phase2-preserved. Thẻ vận hành phase 3–6 được cấp lại bằng keyVersion mới, registry giữ lịch sử thẻ cũ.

## Sao lưu tự động

Windows Task Scheduler tự chạy **ReleasePass-Full-Backup-21h** lúc **21:00 mỗi ngày**; chỉ cần máy bật và đăng nhập Windows, khóa màn hình vẫn được. Không cần mở Codex. Bản sao mã hóa gồm DB, ảnh thẻ Oracle, APK, runner và khóa/cấu hình/source, lưu ở `D:\JavaCard\backups\full` và `E:\ReleasePassBackups\full`, giữ 7 bản ngày và 4 bản tuần. Trong lúc chụp dữ liệu, thao tác mới tạm bị chặn; sau đó hệ thống mở lại các thành phần trước đó đang chạy. Xem [FULL_BACKUP.md](FULL_BACKUP.md).
