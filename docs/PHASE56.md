# Triển khai, hủy duyệt và rollback

Backend/bridge hiện dùng version 0.6.0. Hợp đồng descriptor nền ở [PHASE34.md](PHASE34.md), schema xuất cho nhóm web/app tại `docs/contracts`. Runner là tiến trình Windows được đăng ký riêng, dùng token tách khỏi login token của Operator.

## Luồng cài

1. Operator gọi `POST /deployments/prepare` với approval_id, runner_id và Idempotency-Key. Backend tạo PREPARED có hạn 5 phút và khóa nghiệp vụ thiết bị.
2. Runner lấy job/file bằng `/runner/jobs/{id}` và `/runner/jobs/{id}/artifact`. Runner xác minh độc lập chữ ký ECDSA, descriptor, registry public key/keyVersion, hash/size/metadata/chứng thư APK và đích.
3. Runner kiểm tra package hiện hành trên serial đã đăng ký. Hash/version phải khớp current deployment. Package ngoài registry đã có trên emulator được chặn để quản trị xử lý.
4. Runner gọi commit online. Backend kiểm tra lại Operator/Approver, thẻ ACTIVE, trạng thái/hạn approval, revision, policy, file trong kho và current deployment trong cùng write transaction. Approval chuyển CONSUMED, job chuyển STARTED.
5. Runner giữ staging bằng Windows read handle có share-read. apksig/ADB được đọc, ghi/xóa file bị Windows chặn. Runner đối chiếu lại base package và hash staging, ghi journal INSTALL_ATTEMPTED bền vững rồi gọi ADB bằng argument list.
6. Runner kéo base.apk đã cài, xác minh certificate, SHA-256 và versionCode trước khi báo SUCCEEDED. Lỗi sau commit giữ approval CONSUMED.

Web cần làm chọn đích/runner, preflight, tiến độ, lỗi, current deployment và phục hồi theo cùng deployment_id. App cần tích hợp runner hoặc gọi lệnh runner do nhóm hệ thống quản lý. Kết quả hiển thị lấy từ backend.

## Runner và API

Admin gọi `POST /runners` với name và Idempotency-Key. Response đầu tiên có id/token. Backend chỉ giữ token digest. Retry trả id và token_returned_once=true. Lưu response đầu ở `data/runner-config.json`, rồi gắn thiết bị bằng `POST /devices/{device_id}/runner` với runner_id.

```powershell
.\.venv\Scripts\python.exe -m releasepass.runner DEPLOYMENT_UUID
```

Runner dùng file lock theo deviceId và journal SQLite ở `data/runner/journal.db`. Chỉ runner được gán mới lấy file, commit và report. Serial giới hạn dạng emulator-N, đường dẫn staging do hệ thống sinh.

| API | Bên gọi / kết quả |
|---|---|
| `POST /runners` | Admin, token trả một lần |
| `POST /devices/{id}/runner` | Admin, chặn thay đổi khi thiết bị có job giữ khóa |
| `POST /deployments/prepare` | Operator theo project, body approval_id/runner_id |
| `GET /deployments/{id}` | Thành viên project xem trạng thái |
| `GET /runner/jobs/{id}` | Runner được gán lấy chứng cứ và expected current artifact |
| `GET /runner/jobs/{id}/artifact` | Runner tải file đã đối chiếu hash |
| `POST /runner/jobs/{id}/commit` | Một lần chuyển ISSUED/PREPARED sang CONSUMED/STARTED |
| `POST /runner/jobs/{id}/report` | Runner gửi status, actual_sha256, actual_version và detail |
| `POST /deployments/{id}/mark-unknown` | Admin ghi nhận STARTED bị gián đoạn với lý do |
| `GET /devices/{id}/deployments` | Lịch sử và current_deployment_id |
| `GET /projects/{id}/history` | Request, approval, deployment và liên kết sự kiện hủy |
| `GET /projects/{id}/history.csv` | CSV theo membership, gồm Auditor |

Report SUCCEEDED bắt buộc hash/version đúng artifact. Report lặp cùng kết quả trả cùng job, kết quả cuối mâu thuẫn trả DEPLOYMENT_REPORT_CONFLICT. Hai commit đồng thời chỉ một bên chuyển trạng thái thành công.

## Khôi phục

Runner ghi COMMIT_ATTEMPTED trước commit. Khi mất phản hồi, lần chạy sau truy vấn cùng job và đối soát Android. Journal đã có attempt hoặc job STARTED/UNKNOWN sẽ chỉ quan sát, giữ nguyên số lần gọi install. Nếu Android ở đúng target, runner báo SUCCEEDED. Nếu thiếu bằng chứng, runner báo UNKNOWN và giữ khóa thiết bị.

Khi UNKNOWN, xác nhận không còn tiến trình cài đang chạy rồi đối soát emulator. Runner được gán gửi report FAILED kèm lý do sau khi xác nhận thất bại, hoặc SUCCEEDED với bằng chứng khớp. Lần triển khai tiếp theo cần approval mới. Backend bảo đảm một lần cấp quyền bắt đầu, Android Package Manager nằm ngoài transaction database.

Snapshot database cũ cần quy trình quản trị và đối chiếu journal/deployment trước khi dùng quyền tồn đọng. Sao lưu database, kho APK, NVM và journal cùng nhau.

## Hủy duyệt

Hủy thường dùng `POST /approvals/{id}/revocation-challenges` với card_id/reason, đúng người duyệt và thẻ ACTIVE. App hiển thị nội dung hủy, lấy PIN mới nhập rồi gọi bridge `/decisions/sign`. Applet ký action=3 và lưu biên nhận mã hóa. Completion ghi bảng revocations với descriptor/signingInput/signature/counter, chuyển approval gốc REVOKED.

Hủy khẩn cấp dùng `POST /approvals/{id}/emergency-revoke` bởi Admin với reason, ghi sự kiện quản trị server-side. Job PREPARED của approval chuyển CANCELLED. Approval đã CONSUMED trả DEPLOYMENT_ALREADY_STARTED.

Hủy và commit dùng SQLite write transaction. Hủy thắng sẽ chặn commit, commit thắng thì hủy trả đã bắt đầu. Thu hồi thẻ vô hiệu challenge và các approval ISSUED, public key lịch sử được giữ để kiểm tra bằng chứng.

## Rollback

Developer gọi `POST /rollback-requests` với target_deployment_id từng SUCCEEDED, approver_id và reason. Backend tìm current deployment cùng thiết bị, đối chiếu package, yêu cầu versionCode mục tiêu thấp hơn và tạo DRAFT action=2 với from_deployment_id bất biến. Sau đó dùng submit, signing challenge, bridge ký, prepare và runner như release.

Backend kiểm tra base khi submit, tạo challenge, hoàn tất và commit. Runner kiểm tra hash/version base trước commit và ngay trước ADB. Base thay đổi trả VERSION_CONFLICT. Runner dùng `adb install -r -d --no-streaming` cho fixture debug đã thử trên Pixel_7. ADB có giới hạn downgrade tùy APK/image. [Tài liệu ADB](https://android.googlesource.com/platform/packages/modules/adb/+/refs/heads/main/docs/user/adb.1.md)

Descriptor RELEASE giữ 25 tag. ROLLBACK thêm tag 26 fromDeploymentId[16] và 27 reasonHash[32]. REVOKE_APPROVAL thêm tag 26 approvalToRevokeId[16], 27 originalDescriptorHash[32] và 28 reasonHash[32]. Tag đủ và tăng dần theo action, action luôn nằm trong bytes đã ký.

## Kiểm chứng trên máy

```powershell
.\.venv\Scripts\python.exe -m pytest -q
$env:RELEASEPASS_NATIVE_UI='1'
node --test tests/demo_ui.test.cjs
.\.venv\Scripts\python.exe scripts/phase36_acceptance.py --serial emulator-5554
```

Acceptance dùng tài khoản lab, cập nhật PIN demo, cấu hình policy cho package fixture mới, tạo môi trường/device/runner và chạy Oracle → Windows PC/SC → HTTP backend/bridge → runner → Emulator. Báo cáo `build/reports/phase36-live.json` ghi chuỗi v1 → v2 → rollback v1, hash APK kéo lại, hủy có chữ ký, lịch sử/CSV và số biên nhận.

Các test lỗi gồm unsigned/tampered APK, sửa descriptor, sai public key, expiry, role removal, counter replay, challenge thuộc login khác, completion/commit đồng thời, race hủy/commit, staging bị ghi và runner restart sau commit. Fault CAP cho test đổi PIN được build riêng trong thư mục tạm, CAP vận hành không có lệnh fault injection.
