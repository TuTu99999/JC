# Nghiệm thu và bàn giao bản lab

Ngày 08/11/2026. Phạm vi bàn giao gồm applet, backend, bridge, runner và web demo tối giản. Giao diện web/app sản phẩm vẫn thuộc nhóm phụ trách giao diện.

## Mở demo trên máy hiện tại

Chạy nguyên lệnh này trong PowerShell, không cần mở VS Code trước:

```powershell
& 'D:\JavaCard\.venv\Scripts\python.exe' 'D:\JavaCard\scripts\open_lab.py'
```

Launcher khởi động Oracle/backend/bridge nếu chưa chạy, đăng nhập năm tài khoản lab theo vai trò và mở `/demo/lab.html`. Launcher yêu cầu bộ dữ liệu nghiệm thu đã có trên máy: `demo-credentials.json`, `demo-card.json`, `runner-config.json`, `phase36-package.json`, hai artifact v1/v2 và device đã gắn runner. Chạy từ thư mục khác vẫn được.

Android Emulator cần đang chạy khi bấm cài. Nếu đã tắt emulator, dùng lệnh đầy đủ sau rồi chờ khởi động xong:

```powershell
$env:ANDROID_USER_HOME = 'D:\JavaCard\data\android-user'
Start-Process -FilePath "$env:LOCALAPPDATA\Android\Sdk\emulator\emulator.exe" -ArgumentList '-avd','Pixel_7','-port','5554','-no-snapshot-save','-no-window','-no-audio','-gpu','swiftshader_indirect' -WindowStyle Hidden
```

NVM được giữ ở `data/oracle-card/card.nvm`. Không build/nạp lại CAP mỗi lần trình bày. Màn hình thẻ riêng vẫn ở `/demo/`, API ở cổng 8000 và 8765 `/docs`. Chỉ giữ một màn hình kết nối đầu đọc tại một thời điểm.

## Kịch bản bấm trên web

1. Chọn APK v2, điền lý do, bấm **Tạo và gửi yêu cầu phát hành**. Backend dùng tài khoản Developer.
2. Bấm **Kết nối thẻ Oracle**, **Lấy bản mô tả để ký duyệt**. Kiểm tra package, version, SHA-256 và đích.
3. Bấm **Điền PIN demo**, **Ký quyết định đang hiển thị**. PIN được gửi tới bridge cục bộ. Backend kiểm tra chữ ký ECDSA và trạng thái quyền.
4. Bấm **Chuẩn bị cài**, **Chạy cài / đối soát job**. Runner kiểm tra APK rồi commit; job phải SUCCEEDED và hiện hash thực tế. Approval chuyển CONSUMED.
5. Trong lịch sử chọn deployment v1 thành công cũ, bấm **Tạo rollback về bản này**. Lặp lại lấy descriptor, nhập PIN, ký, chuẩn bị và chạy. Đây là chữ ký ROLLBACK riêng.
6. Tạo yêu cầu v2 mới, ký duyệt, bấm **Tạo bản mô tả hủy duyệt**, nhập PIN và ký. Approval chuyển REVOKED, nút chuẩn bị cài bị khóa.
7. Điền PIN rồi **Xác thực PIN và đọc hồ sơ / biên nhận**. Có thể sửa tên/email/đơn vị, lưu vào thẻ và đồng bộ backend. Mã nhân viên giữ bất biến.
8. Nếu bị mất phản hồi sau ký, xác thực/đọc biên nhận, nhập đúng chỉ số và bấm **Gửi lại biên nhận đã ký**. Không ký lại chỉ để thử mạng. Backend vẫn kiểm tra hiệu lực challenge khi gửi lại.
9. Khi kết thúc, bấm **Ngắt thẻ và đăng xuất tất cả vai trò demo**.

Đổi PIN có form riêng; nhập PIN cũ ở ô phía trên và PIN mới hai lần. Sau đổi phải kết nối lại. PIN mới chỉ giữ trong bộ nhớ tab. Nếu thay PIN thủ công, file PIN dev có thể cũ; launcher so salt công khai để không tự điền PIN cũ. Khi mở phiên mới, người dùng nhập PIN mới bằng tay. Không nhập sai nhiều lần trên thẻ đang trình bày.

Demo chứa nhiều tài khoản cùng tab để trình bày vai trò. Backend kiểm tra quyền từng API; đây chưa phải giao diện đăng nhập và quản trị người dùng của sản phẩm. Token/pairing nằm trong sessionStorage, PIN không được lưu ở đó. Fragment khởi tạo được xóa sau khi đọc. Không chụp hoặc chia sẻ fragment/file bí mật.

## Bằng chứng kiểm thử

| Lớp kiểm tra | Kết quả đã chạy |
|---|---|
| Python | 88 bài toàn suite, một bài migration mới và 5 bài launcher Android mới, tổng 94 bài khác nhau đạt |
| JavaScript | 9 bài đạt, gồm form chính sách/đổi PIN và các handler Oracle/Emulator |
| Chính sách PIN | 180 ngày mặc định, Admin chỉnh, chặn PIN hiện tại/PIN trước, proof đổi PIN, expiry/replay/mất phản hồi qua Oracle |
| Rollover theo hạn | Oracle/Windows PCSC thật tự đổi khóa v4 → v5, giữ PIN/AES/profile/receipt/counter, restart giữ khóa mới; live-key-rotation.json |
| E2E native | Oracle → Windows PC/SC → HTTP → runner → emulator: v1 → v2 → v1, hủy duyệt, hồ sơ/PIN/lịch sử, `phase36-live.json` |
| E2E các nút demo | JavaScript thực tế của trang + DOM tối thiểu + HTTP/Oracle/Emulator thật: cài v2, rollback v1, hủy duyệt, hồ sơ/biên nhận, chặn gọi runner trái quyền; `lab-ui-e2e.json` |
| APK native | Client Java trong Android thực hiện xác thực/đọc hồ sơ, ký/cài v2, ký rollback/cài v1, ký hủy và đọc lại biên nhận; android-demo-e2e.json |
| Restart/mất nguồn | Oracle giữ khóa/retries/identity; đổi PIN tại bốn điểm cắt nguồn; đầy 32 receipt rồi đổi PIN/restart |

Thời điểm kiểm tra demo phát hành, quyền điều khiển trình duyệt trong ứng dụng bị tắt. Vì vậy chưa có kiểm tra trực quan bố cục hoặc thao tác bằng trình duyệt thật cho trang lab mới. E2E handler chạy code trang qua fixture DOM, có cài APK thật; không thay Oracle/Emulator bằng mock. Màn hình thẻ cũ đã được xem trực tiếp ở lần kiểm tra trước. Phần web/app hoàn chỉnh cần nghiệm thu lại sau khi nhóm giao diện tích hợp.

```powershell
Set-Location -LiteralPath 'D:\JavaCard'
.\.venv\Scripts\python.exe -m pytest -q
$env:RELEASEPASS_NATIVE_UI = '1'
node --test --test-concurrency=1 tests/demo_ui.test.cjs tests/lab_ui.test.cjs
```

Hai file JavaScript native dùng cùng đầu đọc, nên chạy lần lượt nếu Node chạy chúng song song:

```powershell
node --test --test-concurrency=1 tests/demo_ui.test.cjs tests/lab_ui.test.cjs
```

Thẻ giữ 32 ô biên nhận/lô; V2 tự archive lô vào backend và kiểm tra ACK có chữ ký trước giải phóng, giữ counter để ký tiếp. Không cần cấp lại ở lần 33. Một lần E2E tạo bốn biên nhận; test Python dùng NVM/DB riêng. Xem [CARD_CONTROLS.md](CARD_CONTROLS.md).

## Ma trận đối chiếu mục 14 của spec

| Ca | Nguồn kiểm tra chính |
|---|---|
| T01–T04, T09 | test_applet.py, test_phase34.py, test_bridge_phase34.py; cấp thẻ và xác thực còn có native acceptance |
| T05–T06 | test_oracle_phase34.py: hồ sơ/receipt, đầy thẻ, đổi PIN và bốn điểm cắt nguồn |
| T07 | test_phase34.py: sửa IV/ciphertext/MAC và xác minh độc lập |
| T08, T27, T31 | native acceptance, capability probe, lab UI E2E qua PC/SC; codec P1=01 được ghi rõ |
| T10–T13 | test_releases.py, test_backend.py, test_deployments.py |
| T14–T18 | test_deployments.py: commit đồng thời, dùng lại, lỗi/mất phản hồi/crash và race hủy |
| T19–T21 | test_deployments.py và native rollback v2 → v1 |
| T22 | test_oracle_phase34.py và test_bridge_phase34.py: đầy thẻ, mất phản hồi, gửi lại receipt |
| T23–T24 | test_bridge.py, test_backend.py, test_releases.py, live-smoke.json |
| T25 | Registry giữ public key lịch sử; test_backend.py reissue/revoke và test_deployments.py mất quyền rồi cấp lại |
| T26, T28–T30 | test_bridge.py/test_backend.py, test_oracle_persistence.py, demo_ui.test.cjs, oracle-demo-restart.json |

Bảng nêu lớp bằng chứng, không khẳng định mọi ca âm đã được bấm trên web sản phẩm. Test race/mất mạng dùng lỗi có kiểm soát; fault CAP chỉ tồn tại trong test, không được nạp vào runtime vận hành.

## Xử lý sự cố và UNKNOWN

- **READER_BUSY / phiên thẻ khác:** ngắt thẻ ở tab cũ rồi kết nối lại. Sau reset phải nhập PIN mới cho phiên; không tự retry PIN hoặc ký.
- **PREPARED chưa commit:** sửa kết nối/Emulator rồi chạy cùng job. Nếu không muốn tiếp tục, Admin hủy approval để CANCELLED và nhả thiết bị.
- **STARTED/UNKNOWN hoặc mất phản hồi cài:** chọn cùng job và bấm đối soát. Journal khiến runner chỉ quan sát APK đã cài, không lặp ADB install. Khớp hash/version mục tiêu thì SUCCEEDED; chưa rõ giữ UNKNOWN và khóa thiết bị.
- **UNKNOWN không khớp:** quản trị viên kiểm tra thiết bị, file staging/journal và log runner. Chỉ runner được báo FAILED sau khi xác định kết quả; approval vẫn CONSUMED. Không xóa journal/đổi UNKNOWN về PREPARED để thử lại.
- **ADB lỗi:** có thể package manager đã hoàn tất dù mất phản hồi; hệ thống giữ UNKNOWN khi không chứng minh được thất bại. Lần cài tiếp theo cần kết thúc đối soát và xin duyệt mới.
- **Thẻ đầy:** bridge tự lưu trọn lô và kiểm tra ACK trước giải phóng. Nếu mạng/DB/ACK lỗi, giữ dữ liệu và sửa kết nối rồi thử lại. Có nút archive chủ động trên web; không reset counter hoặc cấp lại chỉ để giải phóng.

## Sao lưu, phục hồi và reset demo

Đã có lịch full backup mã hóa 21:00 mỗi ngày bằng Windows Task Scheduler, giữ 7 bản ngày và 4 bản tuần trên D/E. Bao gồm DB, ảnh Oracle, APK, runner, khóa/cấu hình/source; tự dừng nhất quán, mở lại dịch vụ và kiểm tra phục hồi cách ly. Không cần Codex. Chi tiết ở [FULL_BACKUP.md](FULL_BACKUP.md). Các bước dưới đây mô tả nguyên tắc phục hồi/snapshot thủ công.

Trước sao lưu, đăng xuất các UI; dừng nhận job mới và giải quyết PREPARED/STARTED/UNKNOWN. Dừng backend/bridge bằng PID trong `data/backend.pid`, `data/bridge.pid` sau khi đối chiếu đúng process `releasepass.serve`. Dừng Oracle bằng `python -m releasepass.oracle_runtime stop` để lưu NVM. Không sao chép NVM đang chạy hoặc database có writer.

Database chính hiện dùng PostgreSQL. Trước sao chép toàn môi trường, dừng thêm cluster ReleasePass bằng `python -m releasepass.postgres_runtime stop`. Sao lưu cùng thời điểm toàn bộ `data` sang thư mục ngoài `data`, chẳng hạn `D:\JavaCard\backups\lab-<ngày>`, kèm CAP trong `build/card`, source và hợp đồng API. Cần giữ PostgreSQL cluster/cấu hình/khóa DPAPI, artifact blobs, runner journal, NVM/manifest, trust anchor, backend key, GP manager secrets và các cấu hình tương ứng. Bản sao chứa bí mật dev, giới hạn người đọc. Giữ nguyên bản gốc; sau sao lưu chạy lại `releasepass.dev`. Chi tiết mã hóa và chuyển khóa sang máy khác ở [POSTGRESQL.md](POSTGRESQL.md).

Phục hồi vào một thư mục dữ liệu riêng và đối chiếu toàn bộ bộ snapshot trước khi chạy. Không ghép database cũ với NVM/journal mới hoặc ngược lại. Một snapshot cũ có thể làm sống lại approval ISSUED/counter/PIN retries đã dùng sau thời điểm chụp; vì vậy không cho snapshot phục hồi phát hành ngay. Quản trị viên cần vô hiệu hóa phiên/challenge/approval chưa dùng, đối soát mọi deployment với emulator và cấp lại thẻ/khóa nếu không chứng minh được tính liên tục. Giữ bản sao chỉ đọc để tra cứu bằng chứng. Chưa cung cấp chức năng tự động khôi phục phát hành từ snapshot cũ.

Reset demo an toàn bằng môi trường dữ liệu/NVM mới và quy trình cấp lại thẻ có audit. Không xóa hàng approval CONSUMED hoặc sửa counter để tái sử dụng quyền. Trên máy sạch: dựng Python/JDK/Oracle driver theo ORACLE_SETUP.md, build CAP, bootstrap backend, cấp thẻ bằng demo_card.py, chạy phase36_acceptance.py để tạo fixture/policy/device/runner, rồi mở open_lab.py. Không reset thẻ demo đang có chỉ để trình bày lại.

## Giới hạn và phân chia bàn giao

Simulator/PCSC chạy thật; khóa ký nằm trong applet giả lập. Người kiểm soát laptop có thể đọc/sửa ảnh giả lập và có thể gọi ADB ngoài ReleasePass. Cơ chế cưỡng chế cài áp dụng tại runner và API được quản lý, không ngăn chủ máy dùng ADB trực tiếp. Bản lab dùng single APK/một signer/versionName literal, fixture debug hỗ trợ downgrade; chưa quản lý split APK/AAB, nhiều cấp duyệt, thẻ vật lý hoặc deploy website thực.

Applet nghiệp vụ dùng AES-CBC + CMAC và KDF trên thẻ, nhưng PIN ngắn cùng snapshot có thể bị thử ngoài môi trường applet khi đối thủ kiểm soát máy; giả lập không cung cấp mức chống can thiệp như thẻ vật lý. Backend/database là nguồn hiệu lực và cần được bảo vệ. Nội dung audit PostgreSQL đã mã hóa AES-GCM, quyền xóa hoặc quay ngược toàn bộ lịch sử vẫn cần kiểm soát riêng ở tầng vận hành. APDU dài dùng Base64 P1=01 để tránh lỗi transport theo nội dung đã gặp; bytes nhị phân gốc vẫn là dữ liệu được ký.

Nhóm web/app nhận `docs/contracts/*.openapi.json`, PHASE34.md, PHASE56.md và INTEGRATION.md. Bridge bổ sung `POST /deployments/{id}/run`: yêu cầu pairing, Origin hợp lệ, đúng Operator đã chuẩn bị job, membership hiện hành và đúng runner cục bộ. Token runner không gửi lên web. Giao diện sản phẩm cần đăng nhập theo người dùng, quản trị role/thẻ và hoàn thiện thông báo lỗi theo spec.
