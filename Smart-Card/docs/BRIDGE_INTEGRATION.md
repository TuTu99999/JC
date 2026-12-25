# Android và JC Oracle V3 — 03/12/2026

## Contract được đối chiếu

- JC: `f2dafa8`, nguồn Bridge `releasepass/bridge.py`, applet/protocol V3.
- Backend tích hợp trong submodule JC: `bb107945d7db857b585219150639488956046d62`, fork `TuTu99999/management-web-ReleasePass`, nhánh `codex/oracle-pcsc-role-monitor`.
- Đây là bản tích hợp mới; checkout web riêng trước đó không tự nhận các API `/oracle`.
- 101 endpoint backend cũ vẫn còn. Các giao tiếp ticket, proof, auth/PIN generation, rollover, quota receipt và ACK V3 đi qua 22 endpoint `/oracle`, phần lớn do Bridge gọi thay ứng dụng.

```text
Android ── HTTP ── FastAPI :8001
   │                   ▲
   └── Card Bridge :8766┘
             │
        PC/SC → Oracle → applet V3
```

## Cài đặt kết nối trên app

Cấu hình máy chủ, dịch vụ Bridge, đầu đọc và mã ghép nối tập trung tại **Cài đặt kết nối**, mở được từ màn đăng nhập hoặc mục Thêm. Đăng nhập chỉ còn tài khoản/mật khẩu và trạng thái đã cấu hình; Thẻ/Ký/Cấp thẻ chỉ hiện trạng thái cùng lối vào cài đặt. Hộp thoại triển khai dùng cấu hình chung, không hỏi lại URL hay mã ghép nối.

Địa chỉ và tên đầu đọc được lưu; mã ghép nối chỉ ở RAM, gắn với phiên đăng nhập và xóa khi đăng xuất/đổi tài khoản/process death. Đổi backend cần đăng xuất. Đổi địa chỉ dịch vụ hoặc nhập mã ghép nối mới làm mất phiên thẻ cũ để kết nối lại. Trên Cài đặt kết nối: lưu mã ghép nối → chọn đầu đọc → kết nối thẻ; nhập PIN tại màn nghiệp vụ sau khi quay lại.

Menu không hiển thị công cụ kiểm tra APK thử nghiệm. Bản Release không còn địa chỉ giả `releasepass.invalid`: có thể cấp `-Preleasepass.backendUrl=<HTTPS URL>` và `-Preleasepass.bridgeUrl=<HTTPS loopback URL>` lúc build hoặc nhập trong Cài đặt kết nối; nếu chưa có backend, màn đăng nhập hiển thị chưa cấu hình. Quy tắc HTTPS/loopback và network security vẫn được giữ.

## Kết nối Emulator

`liveDebug` mặc định backend `http://10.0.2.2:8001`, Bridge `http://127.0.0.1:8766`. Backend có thể đổi trong Cài đặt kết nối; địa chỉ đã lưu trước đây được giữ nguyên, vì vậy kiểm tra lại nếu app vẫn trỏ cổng 8000.

Bridge thực kiểm tra Host chỉ chấp nhận loopback. Sử dụng ADB reverse thay cho `10.0.2.2` khi gọi Bridge:

```sh
adb -s <emulator-serial> reverse tcp:8766 tcp:8766
```

Nếu backend cũng đi qua reverse thì thêm cổng 8001 và nhập backend `http://127.0.0.1:8001` trong Cài đặt kết nối. App không tự chạy ADB. Khi emulator ở máy khác máy Windows chạy Bridge, cần đường chuyển tiếp loopback được cấu hình bên ngoài app; chỉ nhập IP LAN không đáp ứng kiểm tra Host của Bridge.

Ngoại trừ `/health`, mọi lệnh Bridge gửi Bearer của chính phiên Android cùng `X-Bridge-Token`. PIN, pairing và token không lưu vào recovery journal; PIN không gửi tới backend. Bridge/runner giữ quyền APDU, private key, runner credential, commit/report và ADB. Không có API gửi APDU tùy ý trên Android.

## Các thao tác đã nối

| UI | Bridge / backend |
| --- | --- |
| Thẻ → Chọn đầu đọc và kết nối | `GET /readers`, `POST /connect`, `GET /session`, `/capabilities` |
| Xác thực PIN | `POST /verify-pin`; Bridge xử lý auth proof, PIN state và rollover khi cần |
| Đọc dữ liệu trên thẻ | `/profile`, `/quota`, `/storage`, `/receipts?offset=0&limit=32`; hiển thị hồ sơ, số dư, counter và lô biên nhận |
| Thao tác thẻ → Sửa hồ sơ | `POST /profile`; đọc lại nội dung, giữ nguyên employee_code |
| Đồng bộ hồ sơ lên máy chủ | `POST /profile/sync`; đây là thao tác riêng, không tự đồng bộ sau khi sửa |
| Ảnh trên thẻ | `GET/POST /profile/photo`; ảnh upload JPEG được giảm kích thước, tối đa 32000 byte |
| Nhận hạn mức lên thẻ | Chọn grant thực từ `/oracle/cards/{id}/quota-grants`, nhập PIN mới cho `POST /quota/claim`; đọc lại trạng thái ACCEPTED |
| Đối soát hạn mức | `POST /quota/reconcile`; Bridge nộp receipt gốc và đối chiếu checkpoint |
| Lưu trữ và giải phóng biên nhận | `POST /receipts/archive`; Bridge nhận ACK ký từ backend rồi mới giải phóng, Android đọc lại storage |
| Đổi PIN | `/change-pin`; kiểm tra lại registry version/pin_changed_at, kết nối lại sau thao tác |
| Admin → Cấp thẻ mới | Dùng cùng layout Thẻ: `/enrollments/prepare`, `/enrollments/personalize`, kiểm tra registry sau khi hoàn tất |
| Admin → Thao tác thẻ → Đồng bộ thu hồi | `POST /control/sync`; chỉ báo đã ghi thẻ khi `persisted_on_card=true` |
| Ký quyết định | Backend tạo challenge v1/v2, đọc `/oracle/signing-challenges/{id}`, rồi Bridge `/decisions/sign` |
| Nộp lại biên nhận đã ký | `/receipts` tìm đúng challenge/hash/card/owner, `POST /decisions/complete` bằng receipt_index; không ký lại |
| Operator triển khai | `/deployments/{id}/run` giữ contract; native runner kiểm chứng và cài APK trên máy tính |

Admin được kết nối/cấp/thu hồi thẻ nhưng không tự có role Approver. Luồng thẻ dùng scope dự án đang chọn; Admin cần chọn một dự án trước khi mở màn thao tác. Các màn CRUD, quota ledger, profile backend và bộ layout dùng chung vẫn giữ nguyên. Profile/ảnh backend và dữ liệu trên thẻ được phân biệt bằng nhãn thao tác.

## Descriptor và biên nhận

Backend native thay `descriptor_hash` bằng SHA-256 của TLV V3, không phải canonical JSON. Android giữ cả descriptor JSON và bytes V3; trước xác nhận ký, kiểm tra thứ tự tag/độ dài, domain/schema, action, challenge, nonce, request/revision, project/APK/hash/certificate, environment/device, requester/approver/card/key version và context nhóm/comparison. Ràng buộc release/version/size, rollback/revocation và reason hash được đối chiếu với bản review.

TTL challenge và thời hạn approval nằm trong descriptor V3 là hai mốc khác nhau, UI hiển thị cả hai. App không suy ra hiệu lực triển khai từ việc ký thành công; vẫn đọc Verification và trạng thái nhóm từ backend.

Công cụ nhập proof thủ công cũ vẫn còn; complete quyết định native chấp nhận `receipt_hex`, kiểm tra counter/signature/body/hash trùng challenge, không trộn với `quota_receipt` cũ. Backend xác minh ECDSA và chính sách thực tế.

## Lỗi và khôi phục

Bridge trả lỗi `detail.code`; backend trả `error.code`. Client đọc riêng hai envelope và giữ `retries` cho PIN sai. Mã chung 401/403/422 không tự chứng minh thao tác thẻ chưa xảy ra. `PIN_CHANGED_SYNC_REQUIRED` được hiển thị là PIN đã đổi nhưng đồng bộ chưa hoàn tất; dùng PIN mới khi kết nối lại.

Lệnh ký, nhận hạn mức, đổi PIN và personalize được journal mã hóa trước khi gửi, không retry tự động. Mất phản hồi giữ kết quả chưa rõ, chặn lệnh tương tự. Kết quả ký được đọc lại qua backend. Grant được giải quyết khi backend native trả ACCEPTED đúng owner/card/grant. Enrollment được giải quyết bằng đọc registry đúng card đã chuẩn bị. Các cập nhật hồ sơ/ảnh/ACK chỉ xóa journal sau khi đã kiểm tra kết quả tương ứng.

Đối soát hoặc archive native có thể xác nhận lượt ký đã tiêu bằng receipt gốc và checkpoint backend. Điều này không tạo approval. Ứng dụng bỏ lượt ký đang chờ tương ứng, yêu cầu đọc/xác nhận lại trước quyết định mới. Nộp lại receipt để complete vẫn chịu ràng buộc phiên tạo challenge của backend; đăng nhập mới không vượt ràng buộc này. Không khôi phục PIN, pairing hoặc enrollment ticket trong bộ nhớ sau process death.

## Mức kiểm chứng

Unit test dùng binary vectors từ codec JC và HTTP transport fixture để kiểm tra binding, uint64, quota shape, lỗi PIN, không retry, chặn grant trùng, đọc lại backend, phục hồi receipt và phân quyền Admin/Approver. Chữ ký fixture là dữ liệu hình dạng, không phải chữ ký ECDSA hợp lệ. Các test này không chứng minh PC/SC/Oracle/ADB thật hoạt động.

Theo yêu cầu, không chạy test UI. Trước nghiệm thu vẫn cần thử app Android với backend tích hợp, Bridge Windows/PCSC, thẻ Oracle và runner/emulator thật, gồm hai thẻ/quorum, hết hạn PIN/khóa, mất kết nối/restart, archive và rollback.
