# APK mẫu cho test (chỉ dùng dev/test)

Sinh bằng `python tools/apk_fixtures/build_fixtures.py` (chạy từ thư mục gốc repo). Giá trị chính xác (SHA-256 file, SHA-256 certificate, size) nằm trong `fixtures.json`; test nên đọc file này thay vì hard-code.

| File | Package | versionCode / versionName | Khóa ký | Permission khai báo |
| --- | --- | --- | --- | --- |
| `app-v1.apk` | `com.releasepass.demo` | 1 / 1.0.0 | main | INTERNET, ACCESS_NETWORK_STATE, VIBRATE |
| `app-v2.apk` | `com.releasepass.demo` | 2 / 1.1.0 | main | INTERNET, ACCESS_NETWORK_STATE, CAMERA, ACCESS_FINE_LOCATION |
| `app-otherkey.apk` | `com.releasepass.demo` | 2 / 1.1.0-otherkey | other | INTERNET, ACCESS_NETWORK_STATE, VIBRATE |

Dùng cho:
- **Policy**: đặt APK policy với `certificate_sha256` của khóa `main` → v1, v2 hợp lệ; `app-otherkey.apk` phải bị từ chối `APK_POLICY_MISMATCH`.
- **So sánh v1 → v2**: `permissions_added` = CAMERA, ACCESS_FINE_LOCATION; `permissions_removed` = VIBRATE.
- **Rollback**: cài v2 rồi rollback về deployment v1.
- **APK bị sửa**: copy một file rồi đổi một byte → SHA-256 khác, chữ ký APK hỏng.

Đặc điểm: APK không có code (`android:hasCode="false"`), minSdk 24, targetSdk 35, ký APK Signature Scheme v2 + v3, đúng 1 signer. Cài được lên emulator nhưng không có màn hình để mở.

Keystore nằm ở `tools/apk_fixtures/keys/` (mật khẩu test trong script). Giữ lại để certificate không đổi giữa các lần build; xóa đi thì chạy lại script và `fixtures.json` sẽ có cert mới. Không dùng các khóa này cho bất kỳ mục đích thật nào.
