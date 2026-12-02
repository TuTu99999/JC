# ReleasePass — Java Card V3 và web tích hợp

## Bộ web/backend đang dùng

Bản tích hợp hiện tại có React web, FastAPI/PostgreSQL mã hóa, bridge Windows PC/SC nối thẻ Oracle gốc, màn hình APDU che PIN và menu theo role. Source web/BE nằm trong Git submodule `management-web-ReleasePass`, trỏ tới bản tích hợp trong fork của tài khoản `TuTu99999`; repo gốc của nhóm web được giữ riêng làm upstream.

Clone đủ cả applet/core và web/backend:

```powershell
git clone --recurse-submodules https://github.com/TuTu99999/JC.git
```

Nếu đã clone repo JC:

```powershell
git submodule update --init --recursive
```

Trên máy demo đã cấu hình bộ đồng bộ:

```powershell
Set-Location -LiteralPath 'D:\JavaCard'
& '.\.venv\Scripts\python.exe' -B -E -m releasepass.dev
```

- Web: http://127.0.0.1:5173; backend 8001; bridge 8766.
- Log APDU: http://127.0.0.1:8766/apdu-monitor, dành cho Admin, chỉ quan sát các trao đổi thật đi qua bridge và che PIN trước khi ghi buffer.
- [Cấu hình và dữ liệu sau đồng bộ](management-web-ReleasePass/docs/ORIGINAL_SYNC.md).
- [Demo log APDU và phân quyền](management-web-ReleasePass/docs/APDU_MONITOR.md).
- Kiểm tra bản tích hợp: backend 55 test, web 69 test và 40 E2E qua; thẻ gốc được kiểm tra qua PC/SC, giữ khóa v8 và số dư trước/sau restart.

Repo không chứa `.env`, token, khóa vận hành, database, bản backup hay ảnh NVM. Máy mới cần thiết lập dependency và secret riêng theo tài liệu; Git submodule chỉ mang source, không mang dữ liệu thẻ của máy demo. APK Android demo cũ và hướng dẫn phase 0–7 bên dưới dùng API cũ; bộ web/backend hiện tại bàn giao thao tác thẻ cho client trong submodule.

## Bản lab trước khi đồng bộ

Applet Java Card, backend, bridge Windows PC/SC, runner cài Android Emulator, web demo và APK Android demo native. Web/app sản phẩm do nhóm khác xây dựng. Demo phát hành ở http://127.0.0.1:8000/demo/lab.html, mở bằng launcher bên dưới để có phiên lab.

Hiện demo trên máy phát triển chạy **applet V3**: hồ sơ có chức vụ/ảnh mã hóa và hạn mức ký được cấp/nhận bằng PIN + ECC. Đã kiểm tra ký/cài/rollback/hủy qua Oracle thật. [Trạng thái và API V3](docs/CARD_V3.md) · [nghiệm thu](docs/validation/V3_VALIDATION.md). Repo chỉ chứa source/tài liệu, cần cài môi trường và khởi tạo secret riêng trên máy mới.

- [Đặc tả tổng thể](ReleasePass_SPEC.md)
- [Hợp đồng hồ sơ, PIN, APK và ký duyệt](docs/PHASE34.md)
- [Hợp đồng cài, hủy duyệt và rollback](docs/PHASE56.md)
- [Kết nối cho nhóm web/app](docs/INTEGRATION.md)
- [APDU identity và lệnh bổ sung](docs/APDU_V1.md)
- [Bằng chứng kiểm thử](docs/PHASE_STATUS.md)
- [Demo, nghiệm thu và bàn giao phase 7](docs/PHASE7.md)
- [Hạn sử dụng và tự động thay khóa ký](docs/KEY_LIFECYCLE.md)
- [Chu kỳ đổi PIN và chặn dùng lại PIN](docs/PIN_POLICY.md)
- [APK Android demo và cách kết nối Oracle](docs/ANDROID_DEMO.md)
- [PostgreSQL, mã hóa dữ liệu và kết nối pgAdmin](docs/POSTGRESQL.md)
- [Sao lưu toàn bộ lúc 21:00 bằng Windows, lưu D/E và kiểm tra khôi phục](docs/FULL_BACKUP.md)
- [Applet V2: cấp phép tại thẻ và lưu lịch sử vượt 32 biên nhận](docs/CARD_CONTROLS.md)
- [Kiến trúc web, màn hình, API và phân quyền](docs/WEB_ARCHITECTURE.md)
- [Kiến trúc app Android, màn hình, API và phân quyền](docs/APP_ARCHITECTURE.md)
- [Môi trường Oracle](ORACLE_SETUP.md)

## Chạy trên máy hiện tại

```powershell
& 'D:\JavaCard\.venv\Scripts\python.exe' 'D:\JavaCard\scripts\open_lab.py'
```

Lệnh chạy Oracle, backend cổng 8000, bridge cổng 8765 và mở demo theo vai trò. Bật Android Emulator trước khi bấm cài. Hướng dẫn bấm và lệnh mở Emulator nằm trong PHASE7.md. Màn hình thẻ riêng mở bằng `scripts/open_demo.py`. Swagger ở `/docs`, hợp đồng máy đọc ở `/openapi.json` và `docs/contracts`.

## App Android demo

```powershell
& 'D:\JavaCard\.venv\Scripts\python.exe' 'D:\JavaCard\scripts\open_android.py'
```

APK ở `build/android-demo/releasepass-demo.apk`, source ở `android-demo`. Launcher cài và mở app trên Pixel_7, nối cổng 8000/8765 qua ADB reverse để gọi Oracle trên laptop. App có Trang chủ, Thẻ/PIN, Phát hành, Lịch sử và Admin. Chạy `scripts/open_android.py --test` để nghiệm thu client Java bên trong Android với Oracle/PCSC/runner/Emulator thật. Xem ANDROID_DEMO.md để có kịch bản bấm và phạm vi kiểm thử.

## Kiểm tra

```powershell
.\.venv\Scripts\python.exe scripts/build_card.py --output-dir build/card-v3
.\.venv\Scripts\python.exe scripts/build_card.py --source-dir card/legacy-v2/src --output-dir build/card-v2
& D:\DevTools\Corretto25\bin\javac.exe -cp 'build/card-v3/classes;simulator-demo/lib/jcardsim-3.0.5.9.jar' -d build/card/host card/host/StdioCard.java
.\.venv\Scripts\python.exe -m pytest -q
$env:RELEASEPASS_NATIVE_UI='1'
node --test --test-concurrency=1 tests/demo_ui.test.cjs tests/lab_ui.test.cjs
.\.venv\Scripts\python.exe scripts/check_demo_restart.py
```

Test gồm backend/bridge, applet harness, Oracle NVM qua process restart và fault CAP ngắt tại bốn điểm transaction đổi PIN. Test dựng fault CAP riêng trong thư mục tạm. Runtime vận hành dùng CAP đã verifier kiểm tra.

Lệnh build test ở trên ghi vào thư mục riêng, giữ CAP/NVM đang vận hành. Các test protocol cũ dùng `build/card-v2`, các test V3 dùng `build/card-v3`; không ép biến `RELEASEPASS_TEST_CARD_BUILD` sang V3 khi chạy toàn bộ test V2. JDK, SDK Oracle/driver, Android SDK, jCardSim JAR và PostgreSQL phải cài riêng theo tài liệu setup, không được commit vào repo. Lệnh JS native và nghiệm thu live có tạo dữ liệu demo/thao tác thẻ; xem kịch bản trước khi chạy.

## Nghiệm thu toàn luồng Android

Bật Android Emulator đã đăng ký, nhả đầu đọc khỏi các UI/Swagger khác rồi chạy lệnh sau.

```powershell
.\.venv\Scripts\python.exe scripts/phase36_acceptance.py --serial emulator-5554
```

Script nghiệm thu dùng tài khoản lab, đổi PIN demo, cấu hình APK policy và tạo fixture package mới. Nó thực hiện ký/cài v1 → ký/cài v2 → ký rollback/cài v1, hủy có chữ ký và đọc lịch sử/biên nhận. Báo cáo có hash APK thực tế tại `build/reports/phase36-live.json`.

Runner hoạt động bằng job đã chuẩn bị trên backend.

```powershell
.\.venv\Scripts\python.exe -m releasepass.runner DEPLOYMENT_UUID
```

Cấu hình token runner nằm trong `data/runner-config.json`. Database chính dùng PostgreSQL tại `127.0.0.1:55432`, database/schema `releasepass`, cấu hình trong `data/database.json`. Dữ liệu nhạy cảm được mã hóa AES-256-GCM trước khi ghi, khóa được Windows DPAPI bảo vệ. Journal cục bộ ở `data/runner/journal.db`, NVM ở `data/oracle-card/card.nvm`. Approval đã commit giữ trạng thái CONSUMED qua lỗi ADB/restart. Job UNKNOWN cần đối soát trước khi nhả khóa thiết bị.

## Thẻ demo và giới hạn

Thẻ demo hiện chạy applet V3 với hồ sơ/chức vụ/ảnh mã hóa và hạn mức ký. Backend/bridge/runner đã tích hợp V3 cho luồng một người duyệt; giao diện web/Android giữ nguyên. Đã kiểm tra Oracle/PCSC thật: cài v1 → v2 → rollback v1 và ký hủy; số dư từ 100 còn 96, PIN/hồ sơ giữ nguyên. Xem [APDU, trạng thái tích hợp và cách test V3](docs/CARD_V3.md). Ảnh V2 cũ được giữ riêng và có backup mã hóa D/E; không xóa NVM hoặc copy CAP khác đè lên ảnh đang dùng.

PIN mặc định cần đổi sau 180 ngày, khoảng 6 tháng, cảnh báo trước 14 ngày. Admin chỉnh 1–365 ngày trong demo. PIN mới phải khác PIN hiện tại và PIN của lần đổi gần nhất, applet kiểm tra và ký bằng chứng bộ đếm đổi PIN cho backend. Khi đến hạn, chủ thẻ nhập PIN cũ và chọn PIN mới để tiếp tục ký/cài. Chi tiết ở PIN_POLICY.md.

Ảnh trước bổ sung lịch sử PIN được lưu ở `data/oracle-card-pre-pin-policy-20261108`, bản sao nhất quán cùng CAP/source/DB/hồ sơ/12 biên nhận ở `backups/pin-policy-20261108-160332`. Ảnh mới được cấp với cùng PIN demo và hồ sơ đã khôi phục.

Khóa ký có chu kỳ 1–365 ngày do Admin chọn, mặc định 365 ngày, cảnh báo trước 30 ngày. Khi đến hạn, backend chặn quyền cũ; lần chủ thẻ xác thực PIN tiếp theo sẽ tự thay khóa ngay trong applet và đăng ký public key mới. Giữ cùng cardId/PIN/AES/hồ sơ/biên nhận/counter. Demo có mục Admin đặt chu kỳ, không nhập khóa bằng tay. Chi tiết và bằng chứng mất nguồn/mất phản hồi ở KEY_LIFECYCLE.md.

Lần nâng CAP để hỗ trợ rollover đã lưu thẻ cũ ở `data/oracle-card-pre-key-rotation-20261108`; bản sao nhất quán cùng 18 biên nhận/CAP cũ ở `backups/key-rotation-20261108-124526`. Ảnh đang dùng có schema mới; PIN demo được giữ nguyên khi cấp ảnh mới. Các lần rollover về sau giữ nguyên ảnh thẻ.

Bản phase 3–6 được cấp thẻ mới do cấu trúc applet thay đổi. Ảnh phase 2 được giữ tại `data/oracle-card-phase2-preserved`, CAP cũ trong `data/backups/phase2-card-build`. Registry giữ public key lịch sử, thẻ cũ được thu hồi theo luồng cấp lại. PIN demo hiện tại ở `data/demo-card.json`, tài khoản ở `data/demo-credentials.json` và pairing ở `data/bridge-token.txt`.

APDU nghiệp vụ dài dùng codec Base64 P1=01 để xử lý lỗi phụ thuộc nội dung của transport Oracle 26.0 trên máy này. Applet giải mã rồi xác minh và ký bytes descriptor nhị phân gốc. Chi tiết và giới hạn 32 biên nhận có trong PHASE34.md.

Phạm vi là single APK, một signer, versionName literal và emulator lab đã thử. Downgrade được kiểm chứng bằng APK debug tương thích. Oracle SDK được dùng cho phát triển/test/demo theo giấy phép của bộ công cụ. Dữ liệu trong data là bí mật môi trường dev, được gitignore.
