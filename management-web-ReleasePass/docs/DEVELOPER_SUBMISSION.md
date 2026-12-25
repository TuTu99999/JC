# Developer ký xác nhận gửi duyệt

## Trên web

1. Developer tạo yêu cầu phát hành/rollback và lưu bản nháp.
2. Kết nối thẻ cá nhân ở **Thẻ của tôi**.
3. Trong chi tiết yêu cầu, chọn **Ký xác nhận và gửi duyệt**.
4. Kiểm tra nội dung, nhập PIN 6 số trong khung cục bộ rồi ký.
5. Backend kiểm tra chữ ký và chuyển sang **Chờ duyệt** cùng một giao dịch.
6. Approver xem xét và ký duyệt riêng bằng thẻ/PIN của mình. Chữ ký Developer không mở quyền triển khai.

Gửi lại một vòng duyệt cần chữ ký mới. Nội dung sửa trong khi đang mở khung PIN cần được đọc và xác nhận lại. Sai PIN không gửi yêu cầu; sai 3 lần khóa PIN, khởi động lại không mở khóa.

## API

- `POST /release-requests/{id}/submission-challenges` (Idempotency-Key): `{revision, action: "submit" | "resubmit"}`. Chỉ requester có role Developer trong dự án. Backend lấy thẻ ACTIVE duy nhất của người đó; trả operation ID, Card ID, hạn và descriptor.
- `GET /submission-challenges/{id}`: chỉ phiên đăng nhập tạo thao tác, trả ticket có chữ ký backend cho bridge. Alias nội bộ `/oracle/submission-challenges/{id}` phục vụ adapter hiện có.
- `POST /release-requests/{id}/submit` và `/resubmit` (Idempotency-Key): `{revision, confirmation_id, signature_hex}`. Không còn chấp nhận body chỉ có revision. Kiểm tra thẻ/chủ thẻ/role/phiên/key/PIN generation/hạn, chữ ký, nội dung hiện tại; tiêu thụ thao tác và ghi bằng chứng cùng lần chuyển trạng thái.
- `ReleaseView.developer_confirmation`: operation_id, developer_id, card_id, key_version, descriptor_hash, confirmed_at của revision hiện tại. Không trả bằng chứng đầy đủ qua trang tổng quan.

Client khác, gồm Android nếu vẫn gửi body chỉ có revision, cần tích hợp hợp đồng mới trước khi gửi duyệt. Đợt này triển khai giao diện web và cầu nối Oracle, không sửa Android.

## Chữ ký và lưu trữ

Không thay applet/CAP/NVM. Dùng lệnh `AUTH_PROOF` (INS `23`) sẵn có, yêu cầu VERIFY PIN mới; applet tiêu thụ quyền ký bằng chứng đó sau mỗi lần dùng.

Descriptor JSON chuẩn hóa ràng buộc domain riêng, request/release ID, revision đích, gửi/gửi lại, phát hành/rollback, dự án, requester, approvers, APK ID/SHA-256/package/version/size/chứng chỉ/quyền Android, môi trường, thiết bị, baseline, rollback target và lý do.

```text
digest = SHA-256("releasepass.developer-submission.v1\0" || canonical_descriptor)
ticket = AUTH_DOMAIN || challenge_UUID || card_identity || owner_UUID
         || expires_at || digest || login_token_digest
card_signature = ECDSA-P256-SHA256(AUTH_PROOF_DOMAIN || ticket)
```

Backend ký ticket; applet kiểm chữ ký backend và danh tính, sau đó ký bằng khóa riêng trên thẻ. Nonce 32 byte của định dạng AUTH chứa digest nội dung; challenge UUID mới và login digest ràng buộc phiên và chống dùng lại. Kind DB `SUBMISSION` tách biệt `AUTH`, `PROFILE_EDIT` và thử thách Approver. TTL tối đa 5 phút, giới hạn bởi hạn phiên/khóa/PIN.

Thẻ không có màn hình tin cậy: nội dung được xem qua web/bridge trên laptop. Xác nhận này không chứng minh chất lượng APK, nguồn build hoặc thay thế chứng chỉ Android.

- Bảng `developer_submissions` lưu một bằng chứng mỗi request/revision; descriptor/ticket/chữ ký đầy đủ được mã hóa bằng cơ chế backend hiện có. Khóa riêng và PIN không lên backend.
- Không dùng bảng Approval, hạn mức hoặc bộ đếm ký Approver để ghi xác nhận Developer.
- Thay revision không hiển thị bằng chứng cũ như chữ ký của nội dung mới. Lịch sử được giữ.
- Yêu cầu/approval/triển khai đã tồn tại giữ nguyên; mọi lần submit/resubmit mới đều phải ký, không ký bù lịch sử.
- Mất phản hồi: web đọc lại trạng thái và đúng operation_id từ backend trước khi báo thành công.
- Migration 0024 chỉ thêm bảng; giữ nguyên thẻ, Card ID, khóa, PIN, hồ sơ và ảnh.
