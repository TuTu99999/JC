# Tiến độ và bằng chứng phase 0–7

## Cập nhật 26/11/2026 — thẻ demo V3

Đã chuyển thẻ demo sang V3, giữ PIN/hồ sơ và giữ riêng ảnh/CAP V2 có backup D/E. Backend/bridge/runner hỗ trợ nhận hạn mức PIN/ECC, ledger mã hóa và biên nhận V3. Đã nghiệm thu native Oracle/PCSC + PostgreSQL + Emulator: cài v1/v2, rollback v1, ký hủy chặn cài; 100 còn 96 lượt. Giao diện web/Android giữ nguyên. Duyệt đôi/permission diff/freeze vẫn là yêu cầu sản phẩm chưa triển khai. Chi tiết [CARD_V3](CARD_V3.md), [kết quả bàn giao](validation/V3_VALIDATION.md).

## Cập nhật 26/11/2026 — applet V2

Đã nạp applet V2 trên Oracle: grant một thao tác gắn nonce/hash, tự kiểm tra chữ ký/quyền/hạn được backend ký; thu hồi ghi bền khi đồng bộ. Bridge tự archive đủ 32 biên nhận vào PostgreSQL trước ký 33; chỉ giải phóng sau ACK đúng lô, giữ counter/PIN/khóa/hồ sơ. Đã giữ ảnh cũ, lưu 13 biên nhận cũ và cấp ảnh mới có quản trị; luồng thật ký/hủy/archive thêm hai bản, đọc đủ 15 bản lịch sử. Xem [CARD_CONTROLS.md](CARD_CONTROLS.md).

Kiểm thử: 51 bài hồi quy trên PostgreSQL đạt; Oracle riêng ký 33/archive/restart/thu hồi bền đạt; bridge tự archive trước ký 33 đạt; 7 bài JS đạt, hai ca native UI không chạy lại trong lần này. Báo cáo `card-controls-final.xml`, `card-controls-native.xml`, `card-controls-auto-archive.xml`, `card-controls-live.json`. Windows backup 21h đã bật lại và chạy thành công với ảnh V2 cùng 29 bảng.

Phân quyền/trạng thái triển khai vẫn do backend phối hợp kiểm tra; thẻ kiểm tra grant ký chứ không được coi là có đồng hồ độc lập/kết nối mạng. Các mốc phía dưới là lịch sử triển khai trước V2.

## Cấu hình hiện tại ngày 08/11/2026

Oracle Tools + Simulator 26.0, VS Code, backend/bridge 0.6.0 và runner Windows đã chạy nghiệm thu với Android Emulator Pixel_7. Hồ sơ mã hóa, đổi PIN, ký duyệt, cài dùng một lần, hủy duyệt và rollback có code cùng API tích hợp.

| Hạng mục | Kết quả | Bằng chứng |
|---|---|---|
| Build CAP | Oracle converter/verifier đạt, target 3.0.5 | build/card/releasepass/card/javacard/card.cap |
| Python | 88 bài toàn suite, một bài migration mới và 5 bài launcher Android mới đạt, tổng 94 bài khác nhau | pin-policy-full.xml, pin-policy-migration.xml, android-launcher-tests.xml |
| JavaScript UI | 9 bài đạt, gồm cảnh báo/rollover/chính sách PIN và handler qua Oracle/Windows PCSC/cài/rollback/hủy bằng runner/Emulator | tests/demo_ui.test.cjs, tests/lab_ui.test.cjs, javascript-final.txt |
| Chu kỳ PIN và lịch sử | Mặc định 180 ngày, Admin chỉnh 1–365, chặn PIN hiện tại/PIN trước trên applet, proof tăng bộ đếm, quá hạn và khôi phục mất phản hồi trên Oracle | tests/test_pin_policy.py, PIN_POLICY.md |
| Tự thay khóa theo hạn | Oracle/PCSC thật tự đổi v4 → v5 sau PIN; giữ cardId/PIN/AES/profile/4 receipt/counter; proof cũ vẫn xác minh | live-key-rotation.json, automatic-rotation-tests.xml, KEY_LIFECYCLE.md |
| Web demo phát hành | Các nút chạy E2E với dịch vụ thật; bố cục chưa kiểm tra trực quan do quyền điều khiển browser bị tắt | lab-ui-e2e.json, PHASE7.md |
| APK Android demo native | Client Java chạy trong Emulator qua ADB reverse → Oracle/PCSC, xác thực/đọc hồ sơ, ký/cài v2, ký rollback/cài v1, ký hủy/chặn cài và đọc 4 biên nhận mới đạt | android-demo-e2e.json, ANDROID_DEMO.md |
| Hiển thị Android | Đã xem ảnh Android SDK, ứng dụng hiển thị bình thường sau hộp System UI treo lúc khởi động. Bấm UI tự động qua Windows chưa hoàn tất do lỗi window crop is outside captured monitor | android-demo-screen.png |
| Hồ sơ AES/KDF | Vector độc lập, IV mới mỗi lần ghi, MAC trước giải mã, UTF-8 và identity bất biến | tests/test_phase34.py |
| Đổi PIN khi mất nguồn | Bốn điểm ngắt trước chuẩn bị/sau OwnerPIN.update/trước commit/sau commit giữ trạng thái nhất quán | tests/test_oracle_phase34.py |
| Đầy thẻ | Oracle giữ 32 receipt, từ chối ghi đè, đổi PIN/restart rồi đọc lại toàn bộ | tests/test_oracle_phase34.py |
| Ký và chống lặp | Descriptor/TLV, backend challenge, ECDSA DER, counter tăng, retry dùng receipt cũ | test_phase34.py, test_bridge_phase34.py, test_releases.py |
| Cài và rollback thực tế | Oracle → Windows PC/SC → HTTP → runner → emulator, v1 → v2 → v1, hash kéo về khớp | phase36-live.json |
| Thu hồi/hủy | Ký REVOKE_APPROVAL, hủy khẩn cấp, race commit, cấp lại quyền vẫn giữ approval cũ REVOKED | test_deployments.py, permission-regressions.xml |
| Runner phục hồi | Khóa file staging, journal trước commit/install, mất response giữ fail-closed và không cài lại | runner-network-regressions.xml, test_deployments.py |
| Restart thẻ demo | Cùng cardId/keyVersion/public key/retries và API xác thực lại đạt | oracle-demo-restart.json |
| RBAC/history | Audit Admin, lịch sử/CSV theo project, Auditor đọc được kết quả native | phase36-live.json, live-smoke.json |

Tên báo cáo rút gọn nằm trong build/reports. phase36-summary.json tổng hợp kết quả. Bộ pytest có một cảnh báo deprecation Starlette/httpx TestClient.

Thẻ demo phase 3–6 được cấp lại với keyVersion mới do cấu trúc applet thay đổi. Ảnh phase 2 được giữ tại data/oracle-card-phase2-preserved, bản CAP cũ tại data/backups/phase2-card-build. Registry giữ public key cũ và trạng thái thu hồi. PIN demo hiện hành ở data/demo-card.json, chỉ dành cho môi trường dev.

Bản bổ sung rollover cần nâng CAP một lần: ảnh trước nâng ở data/oracle-card-pre-key-rotation-20261108, bản sao nhất quán gồm 18 receipt/CAP/source/DB cũ tại backups/key-rotation-20261108-124526. PIN demo giữ nguyên. Thẻ schema mới đã tự rollover từ keyVersion 4 sang 5, rồi restart vẫn giữ khóa mới. Các kỳ tiếp theo tự thay trên cùng thẻ; Admin chỉ đặt chu kỳ. Xem KEY_LIFECYCLE.md.

Bản chính sách PIN bổ sung pinGeneration và fingerprint lịch sử vào applet. Ảnh trước nâng ở data/oracle-card-pre-pin-policy-20261108, bản sao nhất quán CAP/source/DB/NVM/hồ sơ/12 receipt ở backups/pin-policy-20261108-160332. Ảnh mới keyVersion 6 có cùng PIN demo và hồ sơ đã khôi phục. Biên nhận cũ lưu trong ảnh/bản xuất lịch sử. Restart, xác thực và E2E cài/rollback/hủy đã đạt với ảnh mới.

Giới hạn tích hợp hiện tại gồm single APK/một signer/versionName literal, Android Emulator và fixture debug tương thích downgrade. Approval có thời hạn, backend giữ nguồn trạng thái hiệu lực. Job UNKNOWN cần đối soát, snapshot database cũ cần phục hồi có quản trị. APDU nghiệp vụ dài dùng codec Base64 P1=01 để xử lý lỗi phụ thuộc nội dung của transport Oracle 26.0 trên máy thử, applet giải mã rồi kiểm tra/ký descriptor nhị phân gốc.

Hợp đồng cho nhóm web/app ở PHASE34.md, PHASE56.md, INTEGRATION.md và docs/contracts. Web và APK Android demo có tạo yêu cầu, ký/cài, hủy, rollback, hồ sơ và biên nhận. Phase 7 bản lab đã có E2E và hướng dẫn vận hành/bàn giao trong PHASE7.md cùng ANDROID_DEMO.md. Kiểm tra trực quan trang web lab và nghiệm thu giao diện sản phẩm của nhóm khác vẫn cần thực hiện.

## Nhật ký kiểm chứng JCIDE trước khi chuyển môi trường

Ngày cập nhật: 07/11/2026. Không xem trạng thái cài SDK/driver là bằng chứng applet đã chạy trên JCIDE.

| Hạng mục | Trạng thái | Bằng chứng / việc còn lại |
|---|---|---|
| Phase 0: thiết kế, phân chia và hợp đồng | Đã có baseline | PHASE0_DECISIONS.md, APDU_V1.md, INTEGRATION.md, hai OpenAPI schema, project/cấu hình/build script, APK v1/v2/tampered |
| Build applet với SDK JCIDE | Đạt cả CLI và F7 trong IDE | CLI target 1.5; F7 trong JCIDE target 1.7 + converter 3.0.5 thành công, CAP tại card/bin/Debug/releasepass/card/javacard/card.cap (26.552 byte, log người dùng 23:28:11 ngày 07/11/2026) |
| Applet PIN/enrollment/auth proof | Đạt trên harness và luồng native hiện có | Native HTTP/backend/bridge/PCSC: enrollment proof, PIN sai/đúng, auth proof, reset, revoke và chặn dùng lại đạt 7 bước; PIN bị khóa sau 3 lần sai và giữ qua reset cũng đạt |
| AES-CBC/CMAC, HMAC, PBKDF2, RNG | Đạt với profile HMAC tính trên thẻ | 18 pytest đạt; CardHmac/SHA-256 và PBKDF2 đã đạt vector qua PC/SC/JCIDE; HMAC Signature API native vẫn sai và được giữ trong báo cáo |
| Extended APDU | Đạt trên harness và PC/SC/JCIDE | Payload 256, 512, 4.096 byte; streaming SHA-256 khớp host qua reader JAVACOS T=1 |
| Backend quản trị và registry | Đạt các test hiện có | Login, RBAC, membership, cấp/thu hồi/cấp lại, public key history, expiry, challenge một lần, token/login binding, khóa tài khoản, audit |
| Bridge | Đạt test tích hợp bằng harness và HTTP live | Pairing/origin, độc quyền phiên theo login, PIN không lên backend, backend offline chặn, revoke đóng phiên |
| Windows PC/SC / driver | Đã kết nối applet | SELECT cả applet diagnostic và ReleasePass thành công qua reader JAVACOS; GET_INFO của ReleasePass đúng giao thức, chưa cá nhân hóa |
| Crypto/Extended APDU thực sự trên JCIDE | Đạt capability probe với mode `on-card-sha256` | `qualified=true` với HMAC/PBKDF2 tính ngay trong applet bằng SHA-256; Native Signature HMAC vẫn `passed=false, required=false`; không dùng host/harness thay PC/SC |
| Persistence qua Terminate/restart JCIDE | **Đã kiểm tra: KHÔNG ĐẠT ở Run mặc định** | Cùng fingerprint nội dung CAP, process JCVM đã đổi; identity/khóa PIN/counter không giữ được. Báo cáo native-restart-before.json và native-restart-after.json |
| Android v1 → v2 → v1 | Đạt trên emulator thật | Cả ba lần adb install thành công; kéo base.apk về và so SHA-256 khớp, kiểm tra versionCode |
| Web/app sản phẩm | Không triển khai trong phạm vi này | Swagger hai API là giao diện demo; nhóm khác nhận hợp đồng tích hợp |

## Test đã chạy

- **18 test pytest passed**, 0 failed. Có 1 cảnh báo thư viện Starlette về httpx TestClient; không phải lỗi nghiệp vụ. Bản máy đọc: `build/reports/pytest.xml`.
- HTTP smoke trên service thật: backend/bridge health, OpenAPI, Swagger, admin/non-admin RBAC, bridge pairing/origin, reader enumeration: `build/reports/live-smoke.json`.
- Bài Android fixture: `build/apks/android-probe.json`; package `com.releasepass.capability`, signing identity giống nhau giữa v1/v2. Đây không phải pipeline phát hành có approval gate.
- Native PC/SC capability report: `build/reports/pcsc-capabilities.json`. `qualified=false` khi chưa SELECT được applet; script không tự fallback sang jCardSim.

## Điểm đang chờ ở JCIDE

Máy đã mở JCIDE nhưng có hộp thoại nhắc đăng ký (hiển thị còn 30 ngày). Công cụ điều khiển UI không kết nối được native pipe nên người dùng hỗ trợ mở project/Run. Sau khi bỏ hộp thoại bằng thao tác hợp lệ hoặc đăng ký chính thức:

Cập nhật sau log Build người dùng gửi: lệnh ECJ không có classpath Java Card, dùng source/target 1.7 và chỉ liệt kê hai applet, dẫn tới 200 lỗi gồm `javacard cannot be resolved` và thiếu lớp phụ trợ. JCIDE đang mở đã ghi cấu hình mặc định trở lại file. Sau khi người dùng đóng JCIDE, đã sửa cấu hình version 2 với phần tử `<CPE_LIBRARY>` (không phải `<item kind="CPE_LIBRARY">`), API 305u3, converter `ft305_for_classic`, source/target 1.5, UTF-8 và `-sourcepath` cho các lớp phụ trợ. `.classpath` của trình soạn thảo cũng được bổ sung API.

Đã chạy lại build CAP và kiểm tra riêng lệnh ECJ chỉ truyền hai applet với cấu hình mới: compiler tự tìm đủ 5 lớp, converter với `-useproxyclass` hoàn tất 0 lỗi/0 cảnh báo. Compiler có hai cảnh báo deprecated ở RNG diagnostic. Báo cáo: `build/reports/jcide-config-check.json`. Đây là kiểm tra CLI theo cấu hình đã lưu, **chưa xác nhận Build/Run trong giao diện JCIDE và chưa đạt native gate**. Công cụ `scripts/configure_jcide.py` tái lập cấu hình và từ chối sửa khi JCIDE đang chạy để tránh bị ghi đè.

Log tiếp theo vẫn dùng 1.7/windows-1252 dù `.jcproj` đã sửa. Đã xác định solution `ReleasePass.jcsln` có bản cấu hình Debug riêng tại `.jcideslndata/ReleasePass/BuildAndDebugConfigItem/ReleasePass.a603905470e2a5b8c13e96b579ef0dba`; bản này còn mặc định và được ưu tiên khi IDE nạp solution. Sau khi người dùng đóng IDE, đã cập nhật cả bản Debug đó. Script cấu hình nay cập nhật các snapshot của project ReleasePass trong solution. Kiểm tra CLI đọc trực tiếp snapshot Debug đã tạo đủ 5 lớp và CAP, compiler/converter exit 0: `build/reports/jcide-solution-config-check.json`. Vẫn chờ F7/Run trong giao diện, chưa đạt native gate. Khi mở lại, dùng `D:\JavaCard\ReleasePass.jcsln` để chọn rõ solution đang kiểm tra.

Log F7 tiếp theo xác nhận IDE đã nạp API, sourcepath và UTF-8: **biên dịch Java thành công**, chỉ hai cảnh báo deprecated. IDE vẫn sinh class major 51 (Java 7); đã dùng chính các class tại `card/bin/Debug` để kiểm tra converter 3.0.5 và xác nhận tương thích. Lỗi còn lại trong F7 là `framework.exp ... not found`: IDE chỉ đưa thư mục giải nén API JAR vào exportpath. API JAR có class, bộ export nằm riêng ở `305u3/export_files/api_export_files`. Script cấu hình đã được sửa để thêm `<JCKit_Option><ExportPaths><path>…</path></ExportPaths>` và đổi `ConvertorBinDirPath` về `card/bin/Debug` (trường này thực tế là thư mục OUTPUT `-d`, không phải vị trí chương trình converter). Chạy converter trên class do IDE sinh với SDK export root hoàn tất 0 lỗi/0 cảnh báo: `build/reports/jcide-export-check.json`.

**Cập nhật mới nhất:** người dùng gửi log F7 lúc 23:28:11 ngày 07/11/2026 xác nhận converter trong IDE `conversion completed with 0 errors and 0 warnings`. Đã kiểm tra CAP thực tế 26.552 byte tại `card/bin/Debug/releasepass/card/javacard/card.cap`. Build trong IDE đã đạt. Kiểm tra PC/SC ngay sau đó vẫn trả `CARD_REMOVED` ở cả hai reader; bước tiếp theo là bật PC/SC và Run để nạp applet, sau đó kiểm tra native capability, lifecycle và persistence. Chưa đạt native gate.

**Cập nhật sau Run:** log người dùng có ATR và các APDU do Windows tự gửi để dò loại thẻ; mã 6A82/6A88/6A86 của các lệnh dò đó không phải bằng chứng applet ReleasePass lỗi. Đã kết nối thật qua PC/SC T=1, SELECT diagnostic AID `F052454C5041535302` và ReleasePass AID `F052454C5041535301` thành công. GET_INFO ReleasePass trả protocol 1, chưa cá nhân hóa, còn 3 lượt PIN. Native probe đạt Extended APDU 256/512/4096 + SHA-256, AES-CBC, AES-CMAC, P-256/ECDSA-SHA256 (chữ ký kiểm tra độc lập trên host), RNG smoke, persistent counter qua reset. **HMAC-SHA256 và PBKDF2 1/100/1000 vòng không khớp kết quả chuẩn**; chưa xác định nguyên nhân giữa runtime/SDK và cách dùng API, không tự đổi vector hoặc chuyển harness để tính đạt. Report `build/reports/pcsc-capabilities.json` giữ `qualified=false`, ghi cả kết quả thực tế và kỳ vọng, và tiếp tục các kiểm tra độc lập sau mismatch. Bằng chứng bổ sung SELECT/GET_INFO/ECDSA: `build/reports/pcsc-followup.json`. Gate crypto còn chờ xử lý sai lệch; enrollment/auth native và persistence qua Terminate/restart vẫn chưa kiểm chứng.

**Cập nhật luồng native và bản sửa HMAC:** `scripts/native_flow.py` đã chạy qua service HTTP thật + reader JAVACOS, tạo tài khoản approver thử riêng và đạt 7 bước: cấp quyền, cá nhân hóa/proof, PIN sai giảm retry, PIN đúng + challenge proof, reset giữ identity/xóa auth, revoke đóng session, chặn xác thực thẻ đã revoke. Báo cáo `build/reports/native-flow.json`. Sau đó thử PIN trên chính thẻ chẩn đoán đã revoke: sai 3 lần khóa thẻ, reset giữa các lần vẫn giữ retry, PIN đúng sau khóa trả 6983; public key còn nguyên. Baseline ở `build/reports/native-restart-before.json`. Chưa kết luận Terminate/restart; script check yêu cầu cùng nội dung CAP để tránh nhầm nạp code mới với mất state.

Đã bổ sung `CardHmac` RFC 2104 trong applet và chuyển PBKDF2 diagnostic sang helper này; INS 64 native vẫn giữ nguyên, INS 6A kiểm tra helper riêng. Build CAP với SDK thành công và toàn bộ 18 pytest đạt (bao gồm RFC 4231/key boundaries/PBKDF2 boundaries). Người dùng đã F7/Run bản mới. Native probe `--hmac-mode on-card-sha256` đạt: HMAC RFC 4231/key rỗng/biên 64 byte/key dài 131 byte, PBKDF2 1/100/1000 vòng, các bài crypto/Extended APDU khác đều khớp. `qualified=true` chỉ áp dụng mode tương thích đã chọn; không chứng nhận HMAC Signature API có sẵn. Native benchmark bổ sung: password 64 byte/salt 32 byte/1.000 vòng đạt khoảng 56,69 ms; password 12 byte/salt 16 byte/10.000 vòng đạt khoảng 452,86 ms (`build/reports/native-kdf-benchmark.json`). Đây là số đo môi trường demo, chưa chốt iteration cho production.

Đã chạy lại native_flow 7 bước trên bản CAP mới và chuẩn bị baseline restart với chính CAP đó. Người dùng đóng cửa sổ APDU rồi Run lại; process JCVM thay đổi, fingerprint nội dung CAP giữ nguyên. **Restart persistence không đạt:** applet trở về chưa cá nhân hóa, retry về 3 thay vì trạng thái khóa 0, counter quay về 1 thay vì tiếp tục sau 3. Không coi reset là restart và không giảm yêu cầu SPEC. [Nhà phát hành cũng mô tả Run/Terminate làm mất state](https://javacardos.com/javacardforum/viewtopic.php?t=551). Cần cơ chế lưu/khôi phục được kiểm chứng hoặc runtime phù hợp trước nghiệm thu đầy đủ phase 1/2. Tham số `-reset` chỉ có ý nghĩa reset khi ngắt client, không phải bằng chứng rằng nó xóa EEPROM; không quy nguyên nhân mất state riêng cho tham số này.

Đã thăm dò lưu EEPROM ở một process native riêng với cổng riêng, không tác động JCIDE đang chạy; chưa tạo được image/đường truyền tương thích bằng APDU IO chuẩn, nên không tuyên bố đã có giải pháp lưu trạng thái. Các process thăm dò đã dừng. Giữ gate persistence chưa đạt.

Sau bài restart, đã cấp thẻ demo mới cho tài khoản `approver` qua backend + bridge + JCIDE; xác thực PIN/challenge proof thành công. Thẻ đang ACTIVE, reader đã được giải phóng, token của script đã logout. PIN ở `data/demo-card.json` (không đưa vào báo cáo/Git); xem `docs/DEMO.md`. Không gán lại identity cũ để giả vờ giữ cùng thẻ sau restart. Đây là bản demo trong phiên JCIDE, chưa phải nghiệm thu đầy đủ phase 0–2.

1. Mở `D:\JavaCard\card\ReleasePass.jcproj`.
2. Chọn JCVM:Standard 3.0.5, SDK/converter 305u3, giao thức T=1; bật Enable PCSC Interface.
3. Run và kiểm tra DebugShell báo applet nạp thành công. Không để pyApduTool giữ kết nối.
4. Chạy `.venv\Scripts\python.exe scripts/probe_card.py --hmac-mode on-card-sha256` với profile tương thích đã chọn; giữ nguyên kết quả HMAC native sai trong báo cáo.
5. Test cấp thẻ/xác thực/thu hồi qua backend + bridge trên applet JCIDE, rồi test reset/Terminate/restart riêng. Nếu mất state thì vẫn giữ gate persistence chưa đạt; không đánh dấu phase 1/2 nghiệm thu đầy đủ.

## Các phát hiện đã sửa trong lượt test

- Tách stdout giao thức của Java test runner khỏi log chẩn đoán của jCardSim để không đọc nhầm log thành response APDU.
- RNG diagnostic tái sử dụng instance thay vì tạo mới mỗi APDU; test đã bắt trường hợp hai đầu ra trùng khi liên tục tạo mới trong harness này.
- Response validation không phản hồi PIN/password input; unknown fields bị từ chối, tránh nhầm hợp đồng/field phân quyền.
- Challenge dùng transaction IMMEDIATE trong SQLite; hai request complete đồng thời chỉ một được cấp card session.
- Bridge reset phiên khi lỗi kênh, mất quyền/thẻ bị revoke và khi hết thời gian; host không có endpoint APDU tùy ý hoặc ký phát hành ngoài applet.

Phase 2 hiện là nền quản trị và vòng đời thẻ đã có code/test; chưa đồng nghĩa toàn bộ ReleasePass đã xong. Chưa có phase 3 mã hóa hồ sơ/đổi PIN, phase 4 duyệt APK, phase 5 quyền cài một lần hay phase 6 rollback nghiệp vụ.
